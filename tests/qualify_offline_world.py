"""Prepare a portable source ZIP, then cold-build it in a separate networkless ARM64 container."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tarfile

sys.path.insert(0, '/opt/trasc')
from engine import Engine
import gameplay_rules
import matched_release
import source_updates
import world_sql
import world_target
import takp_build
import takp_runtime
import traditional_build
from integration_traditional_runtime import make_assets


SOURCES = {
    'custom': (matched_release.TRIPTYCH_REPOSITORY, world_target.COMMIT),
    'traditional': (traditional_build.REPOSITORY, traditional_build.REVISION),
    'takp': (takp_build.REPOSITORY, takp_build.REVISION),
}
FIXTURES = Path('/fixtures')


def import_zip(engine, path, operation, **options):
    local = engine.work / 'incoming' / path.name
    shutil.copyfile(path, local)
    try:
        return engine.dispatch(operation, dict(file=local.name, **options))
    finally:
        local.unlink(missing_ok=True)


def prepare(engine):
    repo, revision = SOURCES[engine.profile]
    engine.import_source({'url': repo, 'ref': revision})
    result = engine.dispatch('offline_source_export', {})
    shutil.copyfile(engine.work / result['file'], FIXTURES / 'server.zip')


def setup_world(engine):
    incoming = engine.work / 'incoming'
    if engine.profile == 'takp':
        import_zip(engine, FIXTURES/'quests.zip', 'import_content', kind='quests')
        import_zip(engine, FIXTURES/'maps.zip', 'import_maps')
        engine.sync_content({})
        engine.dispatch('takp_initialize_database', {})
        engine.dispatch('takp_create_account', {'username': 'offlinefixture', 'password': 'qualification-only'})
        return
    import_zip(engine, FIXTURES/'maps.zip', 'import_maps')
    if engine.profile == 'traditional':
        shutil.copyfile(FIXTURES/'peq.zip', incoming/'peq.zip')
        choices = [c for c in engine.database_candidates() if c['kind'] == 'peq_bundle']
        assert len(choices) == 1, choices
        engine.import_database({'selection': choices[0]['id']})
        import_zip(engine, FIXTURES/'quests.zip', 'import_content', kind='quests')
        engine.dispatch('import_content', {'kind': 'assets', 'file': make_assets(engine)})
    else:
        shutil.copyfile(FIXTURES/'seed.zip', incoming/'release-peq.zip')
        engine.import_database({'selection': 'incoming/release-peq.zip!release-peq.sql'})


def qualify_takp_template_setup():
    """Run guided setup in a second named world with source and flat maps already present."""
    root = Path('/takp-template-check')
    projection = root / 'run/template-requirements.json'
    projection.parent.mkdir(parents=True)
    with (FIXTURES/'maps.zip').open('rb') as f:
        digest = hashlib.file_digest(f, 'sha256').hexdigest()
    maps = dict(id='zone-maps', kind='maps', label='Offline TAKP maps', filename='maps.zip', sha256=digest)
    projection.write_text(json.dumps({'files': [maps]}))
    named = Engine(root, 'takp', instance='world2', template_requirements=str(projection))
    try:
        import_zip(named, FIXTURES/'server.zip', 'import_source')
        import_zip(named, FIXTURES/'quests.zip', 'import_content', kind='quests')
        try:
            named.dispatch('takp_setup', {})
        except ValueError as error:
            assert maps['label'] in str(error), str(error)
        else:
            raise AssertionError('Setup continued without the declared TAKP maps')
        import_zip(named, FIXTURES/'maps.zip', 'template_input_import', id=maps['id'])
        named.dispatch('template_input_apply', {'id': maps['id'], 'confirm': True})
        marker = named.work/'maps'/takp_runtime.MARKER
        before = marker.read_bytes()
        zone = named.work/'maps/qeynos.map'
        zone_hash = hashlib.sha256(zone.read_bytes()).hexdigest()
        assert not (named.work/'server/assets'/takp_runtime.MARKER).exists()
        plan = named.dispatch('setup_plan', {'guided': True, 'tasks': [{'operation': 'takp_setup', 'args': {}}]})
        assert 'takp_setup' in [s['operation'] for s in plan['steps']], plan
        named.dispatch('setup_run', {'token': plan['token'], 'confirmed': True})
        assert marker.read_bytes() == before and hashlib.sha256(zone.read_bytes()).hexdigest() == zone_hash
        assert all((named.work/'server/assets'/asset).is_file() for asset in takp_runtime.ASSETS)
        assert named.dispatch('template_inputs_status', {})['inputs'][0]['state'] == 'applied'
        return dict(instance=named.instance, maps_sha256=digest, preserved_zone_sha256=zone_hash,
                    source_assets=True, guided_setup=True)
    finally:
        named.shutdown()


def cold_run(engine):
    assert set(Path('/sys/class/net').iterdir()) == {Path('/sys/class/net/lo')}, 'External interface in offline run'
    assert not list((engine.work/'builds').iterdir()), 'Expected empty build cache'
    template_setup = qualify_takp_template_setup() if engine.profile == 'takp' else None
    engine.config['workers'] = 1
    engine.save()
    import_zip(engine, FIXTURES/'server.zip', 'import_source')
    status = engine.dispatch('offline_build_status', {})
    print(json.dumps(status), flush=True)
    assert status['ready'], status
    if engine.profile == 'custom':
        world_sql.prepare(engine.source_root()/'Release-NMS-Server')
    engine.build({'jobs': 2})
    if engine.profile == 'custom':
        adapted = source_updates.inventory(engine.source_root())
        assert source_updates.identity({k: v['sha256'] for k,v in adapted.items()}) == world_target.TREE
        assert len(world_sql.checks(engine.source_root()/'Release-NMS-Server')) == len(world_sql.REPAIRS)
    setup_world(engine)
    engine.deploy({})
    if engine.profile == 'custom':
        # This baseline seed predates the bot tables. Apply the same verified SQL
        # and migration routine as the launcher, using the locally built binaries.
        bootstrap = incoming_bootstrap(engine)
        matched_release.bootstrap_bots(engine, bootstrap)
        gameplay_rules.migrate(engine, include_bots=True)
        world_sql.audit_bots(engine, repair=True)
        probes = world_sql.probe(engine,engine.source_root()/'Release-NMS-Server')
        print('Triptych offline data checks:', json.dumps(probes), flush=True)
    started = engine.start({})
    assert engine.server_running() and started.get('endpoint', '').startswith('127.0.0.1:'), started
    record = dict(family=engine.profile, instance=engine.instance, endpoint=started['endpoint'],
                  revision=SOURCES[engine.profile][1], runtime=json.loads(Path('/etc/trasc-runtime.json').read_text()),
                  clean_build=True, network='loopback only', deployed=True, started=True)
    if template_setup:
        record['template_setup'] = template_setup
    Path('/evidence/result.json').write_text(json.dumps(record, indent=2)+'\n')
    print(json.dumps(record), flush=True)


def incoming_bootstrap(engine):
    target = engine.work/'incoming/bot_tables_bootstrap.sql'
    with tarfile.open(FIXTURES/'matched.tar.gz') as archive:
        files = [m for m in archive.getmembers() if m.isfile() and Path(m.name).name == target.name]
        assert len(files) == 1 and files[0].size < 10_000_000
        with archive.extractfile(files[0]) as src, target.open('wb') as dst:
            shutil.copyfileobj(src, dst)
    return target


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=['prepare', 'offline'])
    parser.add_argument('family', choices=[*SOURCES, 'template-traditional'])
    args = parser.parse_args()
    if args.family == 'template-traditional':
        from qualify_template_world import qualify
        qualify(args.mode)
        sys.exit(0)
    if args.family == 'takp':
        marker = Path('/etc/trasc-runtime.json')
        original = json.loads(marker.read_text())
        assert original['runtime'] == 'traditional-1.0'
        marker.write_text(json.dumps(dict(original, profile='takp', runtime='takp-1.0',
                                         source_profile='traditional', source_runtime='traditional-1.0')))
    engine = Engine('/work', args.family, instance='world1')
    try:
        (prepare if args.mode == 'prepare' else cold_run)(engine)
    except Exception:
        for path in sorted((engine.work/'logs').glob('*.log')):
            if path.is_file() and path.stat().st_size:
                with path.open('rb') as stream:
                    stream.seek(max(0, path.stat().st_size - 2800))
                    print(path.name, stream.read().decode(errors='replace'), flush=True)
        raise
    finally:
        engine.shutdown()
