"""Exercise the shipped matched installer without an earlier server deployment.

Runs in the published ARM64 runtime with networking disabled. The tiny client
fixture exercises file installation only; physical client gameplay is separate.
"""
import hashlib
import json
from pathlib import Path
import shutil
import sys
import time

sys.path.insert(0, '/opt/trasc')
from engine import Engine, CLIENT_FILES, atomic_json
import gameplay_rules
import matched_release

def sha(path):
    return hashlib.file_digest(path.open('rb'), 'sha256').hexdigest()

def main():
    evidence = Path('/fresh/evidence')
    report = {'result': 'failed', 'network': 'disabled', 'checks': {}}
    engine = None
    try:
        seed = Path('/fresh/seed.zip')
        assert sha(seed) == '4ed5c2f19f7cd1553ca6bdcc1b71ee766e9eb7acc273d806d3710542c0f2442e'
        engine = Engine('/fresh/work')
        shutil.copy2(seed, engine.work/'incoming/release-peq.zip')
        engine.dispatch('import_database', {'selection': 'incoming/release-peq.zip!release-peq.sql'})
        assert 'bot_data' not in engine.mysql('SHOW TABLES;').splitlines()[1:]
        assert not (engine.work/'server/bin').exists()
        assert not (engine.work/'server/shared').exists()
        before = gameplay_rules._rows(engine)
        client = engine.work/'client/current'
        client.mkdir()
        atomic_json(client/'trasc-client.json', {'imported': True, 'fixture': True})
        release = json.loads(Path('/candidate/matched-release.json').read_text())
        shutil.copy2(Path('/candidate')/release['file'], engine.work/'incoming'/release['file'])
        matched_release.pin = lambda: release  # Same pinned bytes carried inside the qualified APK.
        preview = matched_release.preview(engine, {})
        assert not preview['conflicts'], preview['conflicts']
        result = matched_release.apply(engine, {'token': preview['token'], 'confirmed': True})
        assert not (engine.work/matched_release.PENDING).exists()
        assert engine.mysql('SELECT version,bots_version,custom_version FROM db_version;').splitlines()[1] == '9333\t9054\t536'
        after = {(r[0],r[1]): r[2] for r in gameplay_rules._rows(engine)}
        assert all(after.get((r[0],r[1])) == r[2] for r in before)
        assert (engine.work/'server/maps').resolve() == engine.work/'maps'
        shared = list((engine.work/'server/shared').iterdir())
        assert shared and all(p.is_file() and p.stat().st_size for p in shared)
        exports = {}
        for name in CLIENT_FILES:
            paths = [client/name, client/'Resources'/name, engine.work/'server/export'/name]
            hashes = [sha(p) for p in paths]
            assert len(set(hashes)) == 1 and paths[0].stat().st_size
            exports[name] = hashes[0]
        assert sha(client/'dinput8.dll') == json.loads((engine.work/'logs/client-dll-deploy.json').read_text())['sha256']
        report['checks'] = {'production_installer': True, 'versions': [9333,9054,536],
            'retained_rules': len(before), 'client_exports': exports, 'shared_files': len(shared),
            'fresh_bot_schema': True, 'source_commit': result['source_commit']}
        report['result'] = 'passed'
    finally:
        atomic_json(evidence/'fresh-install.json', report)
        if engine:
            shutil.copy2(engine.work/'logs/operation.log', evidence/'operation.log')
            engine.shutdown()
        print(json.dumps(report, indent=2), flush=True)

if __name__ == '__main__':
    main()
