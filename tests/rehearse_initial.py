"""Disposable ARM64 initial build. Real compiler artifacts, seeds and servers, dummy x86 data."""
import sys
sys.path.insert(0,'/opt/trasc')
from pathlib import Path
import hashlib
import secrets
import shutil
import compile_initial as fixture
import initial_world as initial
import client_spellbook
import world_checkpoint as cp
from test_client_spellbook import synthetic
from test_takp_client import pe32

assets=Path('/inputs')
family=sys.argv[1]
cold_build='cold' in sys.argv[2:]


def client(e):
    root=e.work/initial.INPUT/'game'
    root.mkdir(parents=True)
    raw=synthetic(True)
    client_spellbook.BASE_SHA256=hashlib.sha256(raw).hexdigest()
    (root/'eqgame.exe').write_bytes(raw)
    (root/'eqhost.txt').write_text('[LoginServer]\nHost=old.example.org:5999\n')
    if e.profile=='takp':
        for name in ['eqmain.dll','eqgfx_dx8.dll']:
            (root/name).write_bytes(pe32())
        for name in ['eqmac.exe','eqstr_en.txt','spells_en.txt','global_chr.s3d']:
            (root/name).write_bytes(b'fixture')
    token=secrets.token_hex(16)
    cp.write(e.work,initial.INPUT+'/input.json',dict(token=token,format=1,profile=e.profile,
             files=len(list(root.iterdir())),bytes=sum(p.stat().st_size for p in root.iterdir())))
    return dict(__profile=e.profile,token=token,confirmed=True,compile=False,
                username='offlinefixture',password=secrets.token_hex(8))


def exercise(e):
    assert e.work==Path('/work') and initial.status(e)['state']=='empty'
    args=client(e)
    downloads=set()
    def once(component):
        if component in downloads:
            raise AssertionError('Repeated download: '+component)
        downloads.add(component)
    def source(options):
        once('server')
        assert options['ref']==initial.pins(e)['source']
        fixture.source(e)
        if cold_build:
            return
        staged=e.work/'server/bin.staged'
        shutil.copytree(Path('/fixtures/bin.staged'),staged)
        if family=='traditional':
            info=cp.read(staged,'build-info.json')
            eq=initial.independent.eq
            source=cp.read(e.work,'sources/current/trasc-source.json')
            # This fixture imports the exact same archived input twice. Verify
            # that the later timestamp makes the old build ineligible, then
            # reconstruct the original import from the cold build's receipt.
            assert not initial.independent._binary(e,'server/bin.staged')
            assert info['input_sha256']==eq._source_sha_cached(e,e.source_root())
            assert info['source']['type']==source['type']=='archive'
            assert info['source']['archive_sha256']==source['archive_sha256']
            source['imported']=info['source']['imported']
            cp.write(e.work,'sources/current/trasc-source.json',source)
            initial.su.remember(e)
            assert initial.independent._binary(e,'server/bin.staged')
            print('PASS Traditional stale import rejected, original receipt and binaries verified',flush=True)
        if family=='custom':
            # Test-only relocation between two Docker imports of the same
            # pinned rootfs. The production runtime fingerprint includes
            # per-container inode, device and ctime. Reject the stale copy,
            # then bind the disposable copy to this container and require
            # every source, feature and binary hash to pass. A second,
            # cold rehearsal exercises the unmodified on-device build path.
            target=initial.triptych
            if not target.ready_build(e,staged):
                info=cp.read(staged,'build-info.json')
                identity=initial.su.custom_runtime_identity(e)
                assert info['runtime_identity']!=identity
                info['runtime_identity']=identity
                cp.write(staged,'build-info.json',info)
                assert target.ready_build(e,staged)
                print('PASS stale Docker instance rejected and fixture copy verified',flush=True)
    # The prepared archive is reimported using the original method, with
    # the same bytes and recipe as the independent cold build.
    def import_fixture(options):
        e.import_source=real_import
        try:source(options)
        finally:e.import_source=import_fixture
    real_import=e.import_source
    e.import_source=import_fixture
    def fetch(repo,ref,path):
        is_map=ref==initial.pins(e)['maps']
        if not is_map:assert ref==initial.pins(e)['quests']
        once('maps' if is_map else 'quests')
        shutil.copyfile(assets/('maps.zip' if is_map else 'quests.zip'),path)
        return dict(repo=repo,commit=ref,ref=ref)
    e.github_download=fetch
    def seed(engine,archive):
        once('seed')
        shutil.copyfile(assets/'checked-seed.zip',archive)
    initial._fetch_seed=seed
    if family=='custom':
        import matched_release
        pin=matched_release.pin()
        def download(url,dest):
            once('dll')
            assert url==pin['url'],url
            shutil.copyfile(assets/'matched.tar.gz',dest)
            return dest
        e.download=download
    def no_build(*args,**kwargs):
        raise AssertionError('A qualified staged server should not be compiled twice')
    if not cold_build:
        e.build=no_build
    else:
        assert family=='custom'
        e.config['jobs']=3
        e.save()
    assert e.state()['initial']['state']=='staged'
    try:
        if family=='custom' and not cold_build:
            # Exercise both halves of the native handoff. A real local
            # compiler needs Wine and licensed tools on the handheld.
            work=e.enqueue('initial_world',dict(args,compile=True))
            e.queue.join()
            assert work.get('result',{}).get('state')=='compiler',work.get('error')
            assert not e.config['database_imported']
            assert e.state()['initial']['phase']=='compiler'
            print('PASS compiler handoff, continue with approved package',flush=True)
        work=e.enqueue('initial_world',dict(args))
        e.queue.join()
        if work['status']!='done':
            raise AssertionError(work.get('error','Initial worker failed'))
        result=work['result']
    except Exception:
        for name,row in initial.setup.load(e)['rows'].items():
            if row['state'] not in ('optional','verified'):
                print('Review',name,row['state'],row['detail'][:260])
        raise
    assert result['state']=='complete',result
    if cold_build:
        assert cp.read(e.work,cp.REPORT)['build']=='built'
        e.build=no_build
    point=cp.read(e.work,cp.PREVIOUS)
    cp.verify(e.work,point)
    report=cp.read(e.work,cp.REPORT)
    assert report['initial'] and report['checkpoint']==point['id']
    assert report['exported']==(2 if family=='takp' else 8)
    assert e.config['database_imported']
    ui=e.state()
    incomplete=[(row['id'],row['state'],row['detail'][:160]) for row in ui['setup']['rows']
                if row['state'] not in ('verified','optional')]
    print('Setup before Play',ui['setup']['ready'],incomplete,flush=True)
    assert ui['initial']['state']=='complete'
    if family=='traditional':
        assert report['schema']['bots_version']==9055
        print('PASS PEQ bot tables and native migrations',report['schema'],flush=True)
    if family=='custom':
        assert len(report['nms'])==44 and len(report['sql'])==21
    print('PASS initial installation',family,report['build'],report['startup'],report['exported'],flush=True)
    assert (e.work/'client/current/eqgame.exe').exists()
    try:e.dispatch('initial_world',args)
    except ValueError:pass
    else:raise AssertionError('Second install over existing world')
    again=e.dispatch('world_update',{})
    assert again['checkpoint']==point['id'],again['status']
    assert e.start({})['endpoint'].startswith('127.0.0.1:')
    assert e.stop({})['clean_shutdown']
    assert e.dispatch('world_restore',dict(confirmed=True,checkpoint=point['id']))['status']=='restored'
    assert e.start({})['endpoint'].startswith('127.0.0.1:')
    assert e.stop({})['clean_shutdown']
    print('PASS reuse offline, launch, first recovery and restart',family)
    assert ui['setup']['ready'],incomplete


if __name__=='__main__':
    if 'acquire' in sys.argv[2:]:
        initial._fetch_seed(type('Seed',(),dict(profile=family,check_cancel=lambda self:None))(),assets/'checked-seed.zip')
    else:
        e=fixture.isolated(family)
        try:
            exercise(e)
        except Exception:
            for name in ('control.log','world.log','world-migration.log'):
                p=e.work/'logs'/name
                if p.is_file():
                    print(name,p.read_text(errors='replace')[-1250:])
            raise
        finally:e.shutdown()
