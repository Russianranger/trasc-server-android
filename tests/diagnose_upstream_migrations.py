"""Fast disposable SQL diagnostic; final qualification still uses the ARM64 world binary."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import uuid
import zipfile

source = Path(sys.argv[1]).resolve()
seed = Path(sys.argv[2]).resolve()
work = Path('sql-diagnostic').resolve(); work.mkdir(exist_ok=True)
assert hashlib.file_digest(seed.open('rb'), 'sha256').hexdigest() == '4ed5c2f19f7cd1553ca6bdcc1b71ee766e9eb7acc273d806d3710542c0f2442e'
folder = source/'common/database'
struct = re.search(r'struct ManifestEntry \{.*?\n\};', (folder/'database_update.h').read_text(), re.S)[0]
(work/'database_update.h').write_text('#pragma once\n#include <string>\n#include <vector>\n' + struct)
for item in folder.glob('*.inc'):
    shutil.copy2(item, work/item.name)
files = ['database_update_manifest.cpp', 'database_update_manifest_custom.cpp', 'database_update_manifest_bots.cpp']
for name in files:
    shutil.copy2(folder/name, work/name)
(work/'dump.cpp').write_text(r'''
#include "database_update.h"
#include <iostream>
extern std::vector<ManifestEntry> manifest_entries,manifest_entries_custom,bot_manifest_entries;
std::string hex(const std::string &s){std::string out; for(unsigned char c:s){out+="0123456789abcdef"[c>>4];out+="0123456789abcdef"[c&15];} return out;}
void emit(const char *group,const std::vector<ManifestEntry> &v){for(auto &e:v) std::cout<<group<<"\t"<<e.version<<"\t"<<hex(e.description)<<"\t"<<hex(e.check)<<"\t"<<hex(e.condition)<<"\t"<<hex(e.match)<<"\t"<<hex(e.sql)<<"\n";}
int main(){emit("version",manifest_entries);emit("custom_version",manifest_entries_custom);emit("bots_version",bot_manifest_entries);}
''')
subprocess.run(['g++', '-std=c++20', '-O0', *files, 'dump.cpp', '-o', 'dump'], cwd=work, check=True)
with (work/'compiled-manifests.tsv').open('wb') as output:
    subprocess.run([str(work/'dump')], stdout=output, check=True)
entries = []
for line in (work/'compiled-manifests.tsv').read_text().splitlines():
    group, version, *fields = line.split('\t')
    fields = [bytes.fromhex(s).decode() for s in fields]
    entries.append(dict(zip(('group', 'version', 'description', 'check', 'condition', 'match', 'sql'), [group, int(version), *fields])))
db = 'trasc_sql_ci_' + uuid.uuid4().hex[:12]
base = ['mariadb', '--batch', '--raw', '--skip-column-names']
subprocess.run(base, input=('CREATE DATABASE `' + db + '`;').encode(), check=True)

def sql(query, check=True):
    result = subprocess.run([*base, db], input=query.encode(), capture_output=True)
    if check and result.returncode:
        (work/'failed.sql').write_text(query)
        (work/'failed.stderr').write_bytes(result.stderr)
        raise RuntimeError(result.stderr.decode(errors='replace')[-2000:])
    return result.stdout.decode(errors='replace') if result.returncode == 0 else ''

report = {'kind': 'compiled_manifest_sql_diagnostic', 'database': db, 'applied': {}}
try:
    with zipfile.ZipFile(seed) as archive, archive.open('release-peq.sql') as stream:
        process = subprocess.Popen([*base, db], stdin=subprocess.PIPE)
        # Match the production importer's database-selection filtering; the
        # old dump names `peq`, while this diagnostic owns only its unique DB.
        for line in stream:
            if line.lstrip().upper().startswith((b'CREATE DATABASE ', b'USE `', b'USE ')):
                continue
            process.stdin.write(line)
        process.stdin.close()
        assert process.wait() == 0
    sql((source/'utils/sql/bot_tables_bootstrap.sql').read_text())
    original = [int(v) for v in sql('SELECT version,custom_version,bots_version FROM db_version;').strip().split('\t')]
    report['before'] = original
    version_header = (source/'common/version.h').read_text()
    limits = [int(re.search(r'#define ' + name + r'\s+(\d+)', version_header)[1]) for name in
              ('CURRENT_BINARY_DATABASE_VERSION', 'CUSTOM_BINARY_DATABASE_VERSION', 'CURRENT_BINARY_BOTS_DATABASE_VERSION')]
    for group, lower, upper in zip(('version', 'custom_version', 'bots_version'), original, limits):
        planned = []
        for entry in sorted((e for e in entries if e['group'] == group and lower < e['version'] <= upper), key=lambda e:e['version']):
            # Mirror native GetQueryResult/ShouldRunMigration, including planning
            # the whole manifest before any of that manifest's SQL executes.
            result = '\n'.join(' '.join(c for c in row.split('\t') if c != 'NULL') for row in sql(entry['check'], False).splitlines()).strip()
            match, condition = entry['match'], entry['condition']
            missing = {'contains': match in result, 'match': result == match, 'missing': match not in result,
                       'empty': not result, 'not_empty': bool(result)}.get(condition, False)
            if missing:
                planned.append(entry)
        report['applied'][group] = []
        for entry in planned:
            report['current'] = {k:entry[k] for k in ('group','version','description')}
            print('Applying', group, entry['version'], entry['description'], flush=True)
            sql(entry['sql'])
            report['applied'][group].append(entry['version'])
        sql('UPDATE db_version SET `' + group + '`=' + str(upper) + ';')
    report['after'] = sql('SELECT version,custom_version,bots_version FROM db_version;').strip()
    report['result'] = 'passed'
except BaseException as error:
    report['result'] = 'failed'; report['error'] = str(error)
    raise
finally:
    (work/'report.json').write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(report, indent=2), flush=True)
    subprocess.run(base, input=('DROP DATABASE `' + db + '`;').encode(), check=True)
