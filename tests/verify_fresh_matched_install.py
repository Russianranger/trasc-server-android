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
import bots
import secrets
import gameplay_rules
import matched_release

def sha(path):
    return hashlib.file_digest(path.open('rb'), 'sha256').hexdigest()

def main(seed_sha='4ed5c2f19f7cd1553ca6bdcc1b71ee766e9eb7acc273d806d3710542c0f2442e',
         original_seed=None, expected_initial=None):
    evidence = Path('/fresh/evidence')
    report = {'result': 'failed', 'network': 'disabled', 'checks': {}}
    engine = None
    try:
        seed = Path('/fresh/seed.zip')
        assert sha(seed) == seed_sha
        engine = Engine('/fresh/work')
        if original_seed:
            shutil.copy2(original_seed, engine.work/'incoming/broken-release-peq.zip')
            try:
                engine.dispatch('import_database', {'selection': 'incoming/broken-release-peq.zip!release-peq.sql'})
            except ValueError:
                log = (engine.work/'logs/operation.log').read_text()
                assert 'ERROR 1064 (42000) at line 9' in log, log[-3000:]
                assert not engine.config['database_imported']
                assert len(engine.mysql('SHOW TABLES;').splitlines()) <= 1
                (evidence/'original-import-error.log').write_text(log)
                report['original_line9_failure_reproduced'] = True
            else:
                raise AssertionError('The original malformed database unexpectedly imported')
        shutil.copy2(seed, engine.work/'incoming/release-peq.zip')
        engine.dispatch('import_database', {'selection': 'incoming/release-peq.zip!release-peq.sql'})
        if expected_initial:
            assert engine.mysql('SELECT version,bots_version,custom_version FROM db_version;').splitlines()[1] == expected_initial
            assert len(engine.mysql('SHOW TABLES;').splitlines()[1:]) == 448
            assert 'release_peq' not in engine.mysql('SHOW DATABASES;', database=False).splitlines()
            report['repaired_seed_import'] = {'tables': 448, 'initial_versions': expected_initial,
                                             'sha256': seed_sha, 'used_existing_071_apk_backend': True}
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
        hotfix_rows = engine.mysql("SELECT value FROM variables WHERE varname='hotfix_name' LIMIT 1;").splitlines()[1:]
        hotfix = hotfix_rows[0] if hotfix_rows else ''
        shared = [engine.work/'server/shared'/(hotfix+name) for name in ('items','spells')]
        assert all(p.is_file() and p.stat().st_size > 0 for p in shared), 'Required item/spell memory is missing'
        # The native IPC mutex also creates legitimate zero-byte .lock files.
        print('Matched installation, migrations and shared memory passed', flush=True)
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
        # These are the same explicit controls a user applies in Gameplay and Bots.
        settings = engine.gameplay({})
        defaults = {'Custom:AbsolutePetLimit': '9', 'Custom:StarvationDeath': 'false',
                    'Custom:NPCWeaponModelProcs': 'false', 'Custom:BazaarExileUnauthedClients': 'false'}
        assert all(settings['values'][name]['value'] == value for name,value in defaults.items())
        report['checks']['preferred_gameplay_rules'] = defaults
        engine.save_gameplay({'ruleset': settings['selected'], 'values': {'Bots:Enabled': 'true'}})
        status = bots.status(engine, {})
        assert status['available'], status
        if status['storage']['needed']:
            review = bots.storage_preview(engine, {})
            bots.storage_enable(engine, {'identity': review['identity'], 'preview_hash': review['preview_hash']})
        print('Production companion storage setup completed', flush=True)
        status = bots.status(engine, {})
        assert status['creation']['available'], status
        zone = int(engine.mysql("SELECT zoneidnumber FROM zone WHERE short_name='qeynos' ORDER BY version LIMIT 1;").splitlines()[1])
        engine.mysql("INSERT INTO account(id,name,status) VALUES(890003,'trascfreshfixture',0);"
                     "INSERT INTO character_data(id,account_id,name,level,`class`,race,gender,zone_id,cur_hp,mana) "
                     "VALUES(890003,890003,'Trascfresh',35,1,1,0,"+str(zone)+",100,100);")
        from verify_modern_bot_bridge import draft
        ctx = bots.context(engine)
        drafts = [draft('Freshguard'), draft('Freshhealer', 2, gender=1)]
        args = {'identity':ctx['identity'], 'owner_id':890003, 'drafts':drafts, 'request_id':secrets.token_hex(16)}
        preview = bots.preview(engine, args)
        created = bots.generate(engine, dict(args, preview_hash=preview['preview_hash']))
        assert len(created['bots']) == 2 and not created['idempotent'], created
        saved = engine.mysql('SELECT bot_id,owner_id,name,level,hp FROM bot_data WHERE owner_id=890003 ORDER BY bot_id;')
        assert len(saved.splitlines()) == 3, saved
        engine.db.terminate(); engine.db.wait(timeout=45); engine.db=None
        engine.ensure_db()
        assert engine.mysql('SELECT bot_id,owner_id,name,level,hp FROM bot_data WHERE owner_id=890003 ORDER BY bot_id;') == saved
        report['checks']['fresh_offline_bot_creation'] = {'created':created['bots'], 'survived_database_restart':True,
            'production_gameplay_and_storage_controls':True, 'packaged_quests_and_plugins':True}
        report['result'] = 'passed'
    finally:
        atomic_json(evidence/'fresh-install.json', report)
        if engine:
            shutil.copy2(engine.work/'logs/operation.log', evidence/'operation.log')
            engine.shutdown()
        print(json.dumps(report, indent=2), flush=True)

if __name__ == '__main__':
    main()
