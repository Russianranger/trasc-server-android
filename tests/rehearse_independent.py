"""Exercise built-in EQEmu/TAKP on a disposable ARM64 runtime with no external network."""
import json
from pathlib import Path
import shutil
import sys

sys.path.insert(0,'/opt/trasc')
from engine import Engine
import independent_update as update
import qualify_offline_world as cold
import world_checkpoint as cp


def rehearse(e):
    assert e.work == Path('/work') and {p.name for p in Path('/sys/class/net').iterdir()} == {'lo'}
    src = cold.FIXTURES
    cold.import_zip(e,src/'server.zip','import_source')
    e.config['workers'] = 1
    e.save()
    e.build({'jobs': 2 if e.profile == 'traditional' else 3})
    cold.setup_world(e)
    e.deploy({})
    print('PASS installed the original qualified server, database and assets',flush=True)
    client=e.work/'client/current'
    client.mkdir(parents=True,exist_ok=True)
    (client/'eqgame.exe').write_bytes(b'synthetic client sentinel')
    cp.write(e.work,'client/current/trasc-client.json',dict(executable='eqgame.exe',imported=True))
    e.mysql('CREATE TABLE fixture_progress (id INT PRIMARY KEY); INSERT INTO fixture_progress VALUES (35);')
    protected=e.work/'server/quests/global/local-script.txt'
    protected.write_text('retained')
    requests=[]
    def get(repo,ref,path):
        assert (repo,ref)==update.QUESTS[e.profile][:2] and not requests
        requests.append(ref)
        shutil.copyfile(src/'next-quests.zip',path)
        return dict(repo=repo,ref=ref,commit=ref)
    e.github_download=get
    result=e.dispatch('world_update',{})
    print('PASS updated',result['status'],result['schema'],result['counts'],result['build'],'saved rules reinstated',result['rules_restored'],flush=True)
    assert result['build']=='reused deployment' and result['startup']=='started and stopped cleanly'
    assert result['exported']==(2 if e.profile=='takp' else 8)
    assert 'global/local-script.txt' in result['preserved'] and protected.read_text()=='retained'
    previous=update.status(e)['previous']
    assert e.dispatch('world_update',{})['checkpoint']==previous
    assert len(requests)==(0 if e.profile=='takp' else 1), requests
    print('PASS repeated offline check reused deployment, client export and recovery point',flush=True)
    e.ensure_db(existing_only=True)
    e.mysql('UPDATE fixture_progress SET id=36;')
    for level in (35,36):
        point=update.status(e)['previous']
        assert e.dispatch('world_restore',dict(checkpoint=point,confirmed=True))['status']=='restored'
        e.ensure_db(existing_only=True)
        assert e.mysql('SELECT id FROM fixture_progress;').splitlines()[1:]==[str(level)]
        assert protected.read_text()=='retained'
        assert (client/'eqgame.exe').read_bytes()==b'synthetic client sentinel'
        assert e.start({})['endpoint'].startswith('127.0.0.1:')
        assert e.stop({})['clean_shutdown']
        print('PASS restored and started offline with progress',level,flush=True)
    assert update.status(e)['installed']==update.revision(e)


if __name__=='__main__':
    family=sys.argv[1]
    assert family in ('traditional','takp')
    if family=='takp':
        marker=Path('/etc/trasc-runtime.json')
        original=json.loads(marker.read_text())
        marker.write_text(json.dumps(dict(original,profile='takp',runtime='takp-1.0',
                                         source_profile='traditional',source_runtime='traditional-1.0')))
    engine=Engine('/work',family)
    try:
        rehearse(engine)
    except Exception:
        for name in ('operation.log','world.log','control.log','server-build.log'):
            path=engine.work/'logs'/name
            if path.is_file():
                with path.open('rb') as log:
                    log.seek(max(0,path.stat().st_size-1200))
                    print(name,log.read().decode(errors='replace'),flush=True)
        raise
    finally:
        engine.shutdown()
