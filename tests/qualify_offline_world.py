"""Prepare a portable source ZIP, then cold-build it in a separate networkless ARM64 container."""
import argparse
import json
from pathlib import Path
import shutil
import sys
import tarfile

sys.path.insert(0, '/opt/trasc')
from engine import Engine
import gameplay_rules
import matched_release
import takp_build
import traditional_build
from integration_traditional_runtime import make_assets


SOURCES = {
    'custom': (matched_release.TRIPTYCH_REPOSITORY, matched_release.pin()['source_commit']),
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


def cold_run(engine):
    assert set(Path('/sys/class/net').iterdir()) == {Path('/sys/class/net/lo')}, 'External interface in offline run'
    assert not list((engine.work/'builds').iterdir()), 'Expected empty build cache'
    engine.config['workers'] = 1
    engine.save()
    import_zip(engine, FIXTURES/'server.zip', 'import_source')
    status = engine.dispatch('offline_build_status', {})
    print(json.dumps(status), flush=True)
    assert status['ready'], status
    engine.build({'jobs': 2})
    setup_world(engine)
    engine.deploy({})
    if engine.profile == 'custom':
        # This baseline seed predates the bot tables. Apply the same verified SQL
        # and migration routine as the launcher, using the locally built binaries.
        bootstrap = incoming_bootstrap(engine)
        matched_release.bootstrap_bots(engine, bootstrap)
        gameplay_rules.migrate(engine, include_bots=True)
    started = engine.start({})
    assert engine.server_running() and started.get('endpoint', '').startswith('127.0.0.1:'), started
    record = dict(family=engine.profile, instance=engine.instance, endpoint=started['endpoint'],
                  revision=SOURCES[engine.profile][1], runtime=json.loads(Path('/etc/trasc-runtime.json').read_text()),
                  clean_build=True, network='loopback only', deployed=True, started=True)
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
