"""Package only native binaries which passed the full migration/bot gate."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tarfile

root = Path('native/work')
report = json.loads(Path('native/evidence/native-bots.json').read_text())
assert report['result'] == 'passed' and report['profile'] == 'custom'
out = Path('dist/server'); out.mkdir(parents=True, exist_ok=True)
bundle = out / 'matched'; (bundle / 'bin').mkdir(parents=True, exist_ok=True)
names = ('world', 'zone', 'loginserver', 'shared_memory', 'ucs', 'eqlaunch', 'queryserv', 'export_client_files')
hashes = {}
for name in names:
    source = root / 'fixture/server/bin' / name
    hashes[name] = hashlib.file_digest(source.open('rb'), 'sha256').hexdigest()
    assert hashes[name] == report['checks']['native_compilation'][name]
    shutil.copy2(source, bundle / 'bin' / name)
record = {'format': 1, 'profile': 'custom', 'source_commit': report['source_revision'],
          'launcher_commit': os.environ['GITHUB_SHA'], 'binaries': hashes,
          'database_versions': report['checks']['native_migrations']['versions'],
          'runtime_manifest': json.loads(Path('native/runtime-manifest.json').read_text()),
          'bot_creation_bridge': json.loads((root/'fixture/server/bin/build-info.json').read_text())['bot_creation_bridge']}
(bundle / 'release.json').write_text(json.dumps(record, indent=2) + '\n')
for name in ('Release-NMS-Quests', 'Release-NMS-Plugins'):
    shutil.copytree(Path('native/source') / name, bundle / name)
shutil.copytree(Path('native/source/Release-NMS-Client/ClientFiles'), bundle / 'ClientFiles')
shutil.copytree(root / 'native-source/utils/patches', bundle / 'patches')
shutil.copytree(root / 'native-source/loginserver/login_util', bundle / 'login_util')
shutil.copytree(Path('native/evidence'), bundle / 'verification')
with tarfile.open(out/'trasc-matched-server-arm64.tar.gz', 'w:gz') as archive:
    archive.add(bundle, arcname='matched')
with tarfile.open(out/'triptych-matched-sources.tar.gz', 'w:gz') as archive:
    # Includes generated ferry/bot C++ inputs and upstream migration sources.
    def include(info):
        return None if '/database/release-peq.zip' in info.name else info
    archive.add(root/'native-source', arcname='Release-NMS-Server', filter=include)
    archive.add('native/source/Release-NMS-Client', arcname='Release-NMS-Client')
    for name in ('Release-NMS-Quests', 'Release-NMS-Plugins'):
        archive.add(Path('native/source')/name, arcname=name)
shutil.rmtree(bundle)
