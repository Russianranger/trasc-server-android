"""Combine independently qualified native and x86 outputs into one pinned update."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tarfile

sha = lambda p: hashlib.file_digest(Path(p).open('rb'), 'sha256').hexdigest()
source = Path('matched-source')
# The reviewed ambush configuration and migration activation token are one release.
sting_settings_sha256 = '1d92e9060c6f2439b9693f2babb4eb4eee89256505257c7bf50460c880ea75e2'
assert sha(source/'Release-NMS-Quests/lua_modules/achievement_quest_sting_settings.lua') == sting_settings_sha256, 'Short Sharp Sting settings require renewed review'
revision = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=source, text=True).strip()
baseline = 'baa6d2659874fed4d2632ee7c5b17ab6f3ae0e2d'
qualified = '8dd1cd0cf4ac092cc746348fa0d51a34808b43e7'
tree = lambda ref: subprocess.check_output(['git', 'rev-parse', ref+':Release-NMS-Server'], cwd=source, text=True).strip()
assert tree(revision) == tree(qualified), 'Server source differs from the native qualification'
work = Path('runtime-work/matched-package'); work.mkdir(parents=True, exist_ok=True)
with tarfile.open('qualified-server/trasc-matched-server-arm64.tar.gz') as archive:
    archive.extractall(work, filter='data')
native = work/'matched'
record = json.loads((native/'release.json').read_text())
assert record['source_commit'] == qualified
client = Path('qualified-client')
dll = json.loads((client/'build.json').read_text())
assert dll['source_identity']['commit'] == revision and sha(client/'dinput8.dll') == dll['sha256']
root = work/'package'; root.mkdir()
shutil.copytree(native/'bin', root/'bin')
for name, digest in record['binaries'].items():
    assert sha(root/'bin'/name) == digest
shutil.copytree(native/'verification', root/'verification')
shutil.copy2(client/'build.json', root/'verification/client-build.json')
shutil.copy2(client/'source-manifest.json', root/'verification/client-source-manifest.json')
(root/'bootstrap').mkdir()
bootstrap = source/'Release-NMS-Server/utils/sql/bot_tables_bootstrap.sql'
assert sha(bootstrap) == '811e5bb0eb87954771b9d11cba313f03f0a15793f19a6f5be059557013a1c0e7'
shutil.copy2(bootstrap, root/'bootstrap/bot_tables_bootstrap.sql')

def groups(path):
    """Use identical group names for current content and old baseline hashes."""
    for prefix, group in [('Release-NMS-Quests/lua_modules/', 'lua_modules'),
                          ('Release-NMS-Quests/', 'quests'), ('Release-NMS-Plugins/', 'plugins'),
                          ('Release-NMS-Client/ClientFiles/', 'client')]:
        if path.startswith(prefix):
            relative = path[len(prefix):]
            if group == 'quests' and relative.startswith('plugins/'):
                return None
            return group+'/'+relative
    for prefix in ('Release-NMS-Server/utils/patches/', 'Release-NMS-Server/loginserver/login_util/'):
        if path.startswith(prefix) and path.endswith('.conf'):
            name = Path(path).name
            return ('patches/' if name.startswith('patch_') else 'opcodes/')+name
    return None

tracked = subprocess.check_output(['git', 'ls-tree', '-r', '--name-only', revision], cwd=source, text=True).splitlines()
for name in tracked:
    destination = groups(name)
    if destination:
        target = root/destination; target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source/name, target)
(root/'client').mkdir(exist_ok=True)
shutil.copy2(client/'dinput8.dll', root/'client/dinput8.dll')
previous = {}
for name in subprocess.check_output(['git', 'ls-tree', '-r', '--name-only', baseline], cwd=source, text=True).splitlines():
    destination = groups(name)
    if destination:
        data = subprocess.check_output(['git', 'show', baseline+':'+name], cwd=source)
        previous[destination] = hashlib.sha256(data).hexdigest()

# The bot and ferry overlays are part of the compiled source archive, not
# reconstructed from an unrelated head during packaging.
with tarfile.open('qualified-server/triptych-matched-sources.tar.gz') as archive:
    ferry = json.load(archive.extractfile('Release-NMS-Server/zone/trasc-ferry-patch.json'))
header_path = 'Release-NMS-Server/common/patches/rof2_limits.h'
header = (source/header_path).read_bytes()
slots = int(re.search(rb'const\s+int\s+SPELLBOOK_SIZE\s*=\s*(\d+)', header)[1])
assert slots == 1440
build = {'profile': 'custom', 'source': {'type': 'github', 'repo': 'Russianranger/Triptych-Triumvirate', 'commit': revision},
         'app': '0.7.1-beta', 'binaries': record['binaries'], 'zone_sha256': record['binaries']['zone'],
         'bot_creation_bridge': record['bot_creation_bridge'], 'ferry_support': ferry,
         'client_compatibility': {'format': 1, 'source_commit': revision, 'spellbook_slots': slots,
                                  'source_header': header_path, 'source_header_sha256': hashlib.sha256(header).hexdigest()}}
(root/'bin/build-info.json').write_text(json.dumps(build, indent=2)+'\n')
record.update(source_commit=revision, server_qualification_commit=qualified,
              launcher_commit=os.environ['GITHUB_SHA'], previous=previous,
              server_git_tree=tree(revision), client_dll_sha256=dll['sha256'],
              files={p.relative_to(root).as_posix(): sha(p) for p in sorted(root.rglob('*')) if p.is_file()})
(root/'release.json').write_text(json.dumps(record, indent=2)+'\n')
out = Path('dist'); out.mkdir(exist_ok=True)
bundle = out/'trasc-matched-0.7.1.tar.gz'
with tarfile.open(bundle, 'w:gz') as archive:
    for path in sorted(root.iterdir()):
        archive.add(path, arcname=path.name)
pin = {'format': 1, 'available': True, 'version': '0.7.1-beta', 'file': bundle.name,
       'url': 'https://github.com/Russianranger/trasc-server-android/releases/download/v0.7.1-beta/'+bundle.name,
       'source_commit': revision, 'sha256': sha(bundle), 'manifest_sha256': sha(root/'release.json'),
       'bytes': bundle.stat().st_size}
Path('backend/matched-release.json').write_text(json.dumps(pin, indent=2)+'\n')
shutil.copy2('backend/matched-release.json', out/'matched-release.json')
# Preserve the native overlay source and provide the exact restored client
# tree alongside it, so every distributed binary has corresponding source.
shutil.copy2('qualified-server/triptych-matched-sources.tar.gz', out/'triptych-matched-sources.tar.gz')
with (out/'triptych-client-source.tar.gz').open('wb') as stream:
    subprocess.run(['git', 'archive', '--format=tar.gz', revision, 'Release-NMS-Client'], cwd=source, stdout=stream, check=True)
print(json.dumps(pin, indent=2))
