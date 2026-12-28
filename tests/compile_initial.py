"""Disposable offline compiler. Cache just the public input archive and staged binaries."""
import sys
import shutil
import json
from pathlib import Path
sys.path.insert(0,'/opt/trasc')
import qualify_offline_world as cold
import world_target
from engine import Engine


def isolated(family):
    assert family in cold.SOURCES
    assert {p.name for p in Path('/sys/class/net').iterdir()} == {'lo'}
    if family == 'takp':
        marker = Path('/etc/trasc-runtime.json')
        marker.write_text(json.dumps(dict(json.loads(marker.read_text()), profile='takp',
            runtime='takp-1.0', source_profile='traditional',source_runtime='traditional-1.0')))
    return Engine('/work',family)


def source(e):
    cold.import_zip(e,cold.FIXTURES/'server.zip','import_source')
    if e.profile=='custom':
        # Offline archive provenance is nested under prepared_source.
        # Reproduce the download receipt only after checking that origin.
        path=e.source_root()/'trasc-source.json'
        meta=json.loads(path.read_text())
        origin=meta['prepared_source']
        assert origin['commit']==world_target.COMMIT
        meta.update(commit=origin['commit'],ref=origin['commit'],repo=origin['repo'],type='github')
        path.write_text(json.dumps(meta))
        e._world_entries=world_target.qualify(e.source_root(),e.check_cancel)
        e._world_target=world_target.TREE


if __name__=='__main__':
    e = isolated(sys.argv[1])
    try:
        e.config.update(workers=1,jobs=2 if e.profile=='traditional' else 3)
        e.save()
        source(e)
        e.build({'jobs':e.config['jobs']})
        staged=e.work/'server/bin.staged'
        if e.profile=='custom':
            assert world_target.ready_build(e,staged)
        shutil.copytree(staged, cold.FIXTURES/'bin.staged')
        print('PASS cold build of',e.profile,flush=True)
    except Exception:
        log=e.work/'logs/server-build.log'
        if log.is_file():
            print(log.read_text(errors='replace')[-1700:])
        raise
    finally:
        e.shutdown()
