"""First install only. Own one private input, never an existing world or a source URI."""
import os
import re
import secrets
import shutil
import time
import zipfile

import client_connection as connection
import client_dll
import client_spellbook
import content_baseline as baseline
import custom_deployment as files
import independent_update as independent
import matched_release
import setup_workflow as setup
import source_updates as su
import takp_client
import takp_runtime as mac
import template_inputs
import traditional_content
import world_checkpoint as cp
import world_target as triptych
import world_update as update

JOURNAL = 'initial-build.json'
INPUT = 'incoming/initial-client'
SEEDS = {
    'custom': ('https://github.com/Russianranger/Triptych-Triumvirate/releases/download/release-2026-12-22/release-peq.zip',
               '480c5099815e5ab9d5e25e8461dbf3e6d2b4db6a14a855e94d9d04873f13d020'),
    'traditional': ('https://db.eqemu.dev/api/v1/dump/archive/peq-1759046415.zip',
                    'ac8649f23d2c3aea2cade138dfe10d46d1b21ad1a80d08ca95f5434fab7f218d')
}
MAPS = ('https://github.com/Russianranger/eqemu-maps','c73d6452bac7397b892091a82eebcaa4a1675084')
CLIENT = 'client/current'
GIB = 1024**3


def supported(e):
    return e.instance == e.profile and (triptych.supported(e) or independent.supported(e))


def pins(e):
    if e.profile == 'custom':
        return dict(source=triptych.COMMIT, maps=MAPS[1], database=SEEDS[e.profile][1])
    return dict(source=independent.revision(e),quests=independent.QUESTS[e.profile][1],
                maps=mac.MAPS_REVISION if e.profile=='takp' else MAPS[1],
                database=independent.tk.SEED_SHA256 if e.profile=='takp' else SEEDS[e.profile][1])


def incomplete(e):
    if e.instance != e.profile:
        return False
    if (e.work/JOURNAL).exists():
        return cp.read(e.work,JOURNAL).get('state') != 'complete'
    return (e.work/INPUT/'input.json').is_file()


def _empty(e):
    if not supported(e) or e.config.get('database_imported') or e.config.get('takp_database_initialized'):
        return False
    for name in (cp.ROOT,'server','database',CLIENT,'client/previous','client/addon-locks.json',
                 'maps','sources/current','sources/managed-source.json','eqemu_config.json',
                 'logs/matched-release.json','backups/matched-update','backups/custom-deployment/journal.json',
                 'builds/client-dll-staged','incoming/source-download.zip','incoming/maps-download.zip',
                 'incoming/quests-download.zip','incoming/initial-seed.zip','incoming/initial-assets.zip',
                 'incoming/takp-quests.zip','incoming/takp-maps.zip','incoming/initial-seed.partial'):
        p=cp.confined(e.work,name)
        if p.exists() and (not p.is_dir() or any(p.iterdir())):
            return False
    return True


def status(e):
    try:
        if not supported(e):
            return dict(state='unsupported')
        record=cp.read(e.work,JOURNAL)
        if record:
            if record.get('profile') != e.profile or record.get('format')!=1:
                raise ValueError('This installation belongs to another profile')
            if record.get('state')=='complete':
                return dict(state='complete',message=record.get('message'),finished=record.get('finished'))
            if record.get('pins')!=pins(e):
                raise ValueError('Build target changed. Keep the unfinished installation for review.')
            if record.get('database_started'):
                if (e.config.get('initial_owner')!=record['token'] or
                        (record.get('database_epoch') and record['database_epoch']!=e.config.get('bot_database_epoch'))):
                    raise ValueError('This database changed during setup. Review this profile before continuing.')
            elif e.config.get('database_imported') or any(cp.confined(e.work,'database').iterdir()):
                raise ValueError('A database appeared during setup. It has been left untouched.')
            return dict(state='resume',phase=record.get('phase'),message=record.get('message'),
                        compile=record.get('compile',False),account=bool(e.config.get('takp_local_accounts')),
                        token=record['token'])
        if not _empty(e):
            return dict(state='existing')
        receipt=cp.read(e.work,INPUT+'/input.json')
        if receipt:
            if (receipt.get('format')!=1 or receipt.get('profile')!=e.profile
                    or not re.fullmatch('[0-9a-f-]{32,36}',str(receipt.get('token','')))
                    or not cp.confined(e.work,INPUT+'/game').is_dir()):
                raise ValueError('Wrong profile for the staged client')
            return dict(state='staged',token=receipt['token'],bytes=receipt['bytes'])
        return dict(state='empty')
    except (ValueError,OSError,TypeError,KeyError,AttributeError) as exc:
        return dict(state='blocked',message=str(exc)[:220])


def pause(e,args):
    if args.get('__profile')!=e.profile or not e.current_job or e.current_job['operation']!='initial_world':
        raise ValueError('No initial build running for this profile')
    e.current_job['pause_after']=True
    return dict(message='Pausing after the current step')


class Paused(Exception):
    pass


def phase(e,r,key,message):
    e.check_cancel()
    if e.current_job and e.current_job.get('pause_after'):
        raise Paused()
    r.update(phase=key,message=message)
    cp.write(e.work,JOURNAL,r)
    e.log('Build Initial World · '+message)
    if e.current_job is not None:
        e.current_job['progress']=dict(phase=key,message=message)


def _exported_original(folder,raw):
    """Trust only the pinned RoF2 base and this launcher's exact derivation."""
    base=connection.lookup(folder,'TRASC-RoF2-original.bin')
    if len(raw)==client_spellbook.PATCHED_SIZE and base.is_file() and not base.is_symlink():
        original=connection.read(base,client_spellbook.BASE_SIZE)
        if client_spellbook._base_supported(original) and client_spellbook.build(original)==raw:
            return original
    raise ValueError('This Custom client needs the original supported RoF2 program or a verified TRASC export.')


def _client(e,r):
    current=cp.confined(e.work,CLIENT)
    stage=cp.confined(e.work,INPUT+'/game')
    if current.exists() and not any(current.iterdir()):
        current.rmdir()
    if not current.exists():
        receipt=cp.read(e.work,INPUT+'/input.json')
        if not receipt or receipt.get('profile')!=e.profile or receipt.get('token')!=r['token']:
            raise ValueError('Client staging changed. Select your original game files again.')
        count=total=0
        for path in stage.rglob('*'):
            e.check_cancel()
            if path.is_symlink() or not (path.is_dir() or path.is_file()):
                raise ValueError('Linked or special file in the selected client')
            if path.is_file() and path.name!='trasc-client.json':
                total+=path.stat().st_size
                count+=1
        if count!=receipt['files'] or total!=receipt['bytes']:
            raise ValueError('The staged client is incomplete. The original is unchanged.')
        exe=connection.lookup(stage,'eqgame.exe')
        raw=connection.read(exe,connection.MAX_EXE)
        connection.pe_info(raw)
        if e.profile=='custom' and not client_spellbook._base_supported(raw):
            _exported_original(stage,raw)
        if e.profile=='takp':
            extra=takp_client.validate_client(stage)
        else:
            if connection.lookup(stage,'eqmac.exe').exists():
                raise ValueError('Use a RoF2 client for this world')
            extra={}
        meta=dict(imported=True,initial=r['token'],executable=exe.name,files=count,bytes=total,
                  imported_at=time.time(),prepared=False,launch_available=False)
        meta.update(extra)
        cp.write(stage,'trasc-client.json',meta)
        current.parent.mkdir(exist_ok=True)
        os.replace(stage,current)
        su._fsync_parent(current.parent)
    if cp.read(current,'trasc-client.json',{}).get('initial')!=r['token']:
        raise ValueError('Another client occupies this profile. Its files have been preserved.')
    if e.profile=='custom':
        # Recreate only this installation's recovery receipt, even on retry
        # after a crash between private activation and receipt publication.
        exe=connection.lookup(current,'eqgame.exe')
        if exe.stat().st_size==client_spellbook.PATCHED_SIZE:
            _,_,identity=connection.local(e)
            if not connection.recovery(e,client_spellbook.KIND,exe,identity):
                patched=connection.read(exe,client_spellbook.PATCHED_SIZE)
                original=_exported_original(current,patched)
                connection.checked_backup(e,client_spellbook.KIND,exe,identity,original,patched)
        check=client_spellbook.status(e)
        if not check.get('patched'):
            if not check.get('can_apply'):
                raise ValueError(check.get('warning','Unsupported Custom executable'))
            client_spellbook.mutate(e,'client_spellbook_apply',dict(confirm_apply=True,revision=check['revision']))
    host=connection.lookup(current,'eqhost.txt')
    desired=connection.default_host(e.profile)
    if not host.is_file() or connection.read(host,connection.MAX_HOST)!=desired:
        e._apply_client_changes(current,{host:desired})


def _reject_unusable_input(e,r):
    # A wrong executable is not a resumable build. Only remove the app's own
    # unactivated staging copy. Preserve cancellation and every ambiguous case.
    if r.get('phase')!='client' or e.cancel.is_set() or not _empty(e):
        return
    root=cp.confined(e.work,INPUT)
    receipt=cp.read(root,'input.json',{})
    if (not cp.confined(root,'.owned').is_file() or receipt.get('token')!=r['token']
            or receipt.get('profile')!=e.profile or not cp.confined(root,'game').is_dir()):
        return
    rejected=cp.confined(e.work,'incoming/.initial-client-part')
    if rejected.exists():
        return
    cp.confined(e.work,JOURNAL).unlink()
    os.replace(root,rejected)
    shutil.rmtree(rejected)


def _source(e):
    if not cp.confined(e.work,'sources/current').exists():
        if e.profile=='custom':
            repo,rev=matched_release.TRIPTYCH_REPOSITORY,triptych.COMMIT
        else:
            server=independent.SERVERS[e.profile]
            repo,rev=server.REPOSITORY,server.REVISION
        e.import_source(dict(url=repo,ref=rev))
    if e.profile=='custom':
        e._world_entries=triptych.qualify(e.source_root(),e.check_cancel)
    elif not independent._source(e):
        raise ValueError('Server source does not match this release')


def _content(e):
    if e.profile=='takp':
        for kind,repo,rev in mac.setup_defaults(e):
            mac.import_content(e,dict(kind=kind,url=repo,ref=rev))
        mac.sync_content(e)
    else:
        if not cp.confined(e.work,'maps/'+baseline.MAPS_MARKER).exists():
            if any((e.work/'maps').iterdir()):
                raise ValueError('Maps appeared during the installation. They were left intact.')
            e.import_maps(dict(url=MAPS[0],ref=MAPS[1]))
        if e.profile=='traditional':
            if not (e.work/'server/quests').exists():
                repo,rev,_=independent.QUESTS['traditional']
                traditional_content.install(e,dict(kind='quests',url=repo,ref=rev))
            if not (e.work/'server/assets').exists():
                # The qualified checkout already supplies all patch and login opcodes.
                archive=cp.confined(e.work,'incoming/initial-assets.zip')
                # This generated archive was reserved at the empty-world gate.
                # A process death during its creation can leave a partial ZIP.
                archive.unlink(missing_ok=True)
                try:
                    with zipfile.ZipFile(archive,'x') as z:
                        for folder in ('utils/patches','loginserver/login_util'):
                            for path in (e.source_root()/folder).glob('*.conf'):
                                z.write(path,'EQEmu/'+folder+'/'+path.name)
                    traditional_content.install(e,dict(kind='assets',file=archive.name))
                finally:
                    archive.unlink(missing_ok=True)
    marker=mac.MARKER if e.profile=='takp' else baseline.MAPS_MARKER
    maps=cp.read(e.work,'maps/'+marker,{})
    if maps.get('commit')!=pins(e)['maps']:
        raise ValueError('Map source differs from the selected world target')
    if e.profile!='custom':
        actual=files.identity(baseline.inventory(e,cp.confined(e.work,'server/quests')))
        if actual!=independent.QUESTS[e.profile][2]:
            raise ValueError('The imported quest set differs from the pinned installation')


def _fetch_seed(e,archive):
    url,want=SEEDS[e.profile]
    if archive.exists() and su._digest(archive,e.check_cancel)==want:
        return
    tmp=archive.with_suffix('.partial')
    try:
        with template_inputs._response(url) as response,tmp.open('wb') as out:
            while True:
                e.check_cancel()
                data=response.read(1024*1024)
                if not data:
                    break
                if out.tell()+len(data)>1024**3:
                    raise ValueError('Unexpected database archive size')
                out.write(data)
        if su._digest(tmp,e.check_cancel)!=want:
            raise ValueError('The fresh database failed its checksum. No SQL was imported.')
        os.replace(tmp,archive)
    finally:
        tmp.unlink(missing_ok=True)


def _traditional_bots(e,r):
    """Initialize only the new pinned PEQ database. Never seed a populated schema."""
    if (e.profile!='traditional' or not r.get('database_started')
            or e.config.get('initial_owner')!=r.get('token') or not r.get('database_epoch')
            or r['database_epoch']!=e.config.get('bot_database_epoch')):
        raise ValueError('Traditional offline bots require the new installation database')
    if r.get('bots_prepared'):
        return
    versions=e.mysql('SELECT bots_version FROM db_version;').splitlines()[1:]
    if versions!=['0']:
        raise ValueError('Unexpected bot version in the fresh PEQ seed. No bot tables were replaced.')
    # The native enable command fetches master when bot_data is missing.
    # Use the exact same 18-table bootstrap from this qualified checkout
    # instead. Its checksum and absence preconditions are checked before SQL.
    if not r.get('bots_started'):
        if 'bot_data' in e.mysql('SHOW TABLES;').splitlines()[1:]:
            raise ValueError('Found existing Traditional bots. The roster was preserved.')
        r['bots_started']=True
        cp.write(e.work,JOURNAL,r)
    sql=e.source_root()/'utils/sql/bot_tables_bootstrap.sql'
    matched_release.bootstrap_bots(e,sql)
    expected=set(re.findall(r'CREATE TABLE `([a-z_]+)`',sql.read_text()))
    if not expected.issubset(e.mysql('SHOW TABLES;').splitlines()[1:]):
        raise ValueError('Traditional bot bootstrap did not finish. Partial tables have been preserved.')
    active=e.mysql("SELECT ruleset_id FROM rule_sets WHERE name=COALESCE("
                   "(SELECT NULLIF(value,'') FROM variables WHERE LOWER(varname)='ruleset'),'default');").splitlines()[1:]
    if len(active)!=1 or not active[0].isdigit():
        raise ValueError('No unambiguous active ruleset in the fresh PEQ seed')
    # Enable native bot migrations in this *fresh* ruleset before deploy()
    # records the initial roster and rules and runs database:updates.
    e.mysql("INSERT INTO rule_values(ruleset_id,rule_name,rule_value) VALUES ("
            +active[0]+",'Bots:Enabled','true') ON DUPLICATE KEY UPDATE rule_value='true';")
    r.update(bots_prepared=True,bot_ruleset=int(active[0]))
    cp.write(e.work,JOURNAL,r)


def _database(e,r,args):
    if not r.get('database_started'):
        if e.config.get('database_imported') or any(cp.confined(e.work,'database').iterdir()):
            raise ValueError('A database appeared during setup. It has been left untouched.')
        e.config['initial_owner']=r['token']
        e.save()
        r['database_started']=True
        cp.write(e.work,JOURNAL,r)
    if e.config.get('initial_owner')!=r['token']:
        raise ValueError('Cannot resume a different database installation')
    if not e.config.get('database_imported'):
        if e.profile=='takp':
            mac.initialize_database(e,{})
        else:
            archive=cp.confined(e.work,'incoming/initial-seed.zip')
            _fetch_seed(e,archive)
            if su._digest(archive,e.check_cancel)!=SEEDS[e.profile][1]:
                raise ValueError('Database archive changed')
            choices=template_inputs._database_choices(e,dict(filename=archive.name),archive)
            if len(choices)!=1:
                raise ValueError('Expected one complete database seed')
            e.import_database(dict(selection=choices[0]['id'],replace=False))
    e.ensure_db(existing_only=True)
    if r.get('database_epoch') and e.config.get('bot_database_epoch')!=r['database_epoch']:
        raise ValueError('The database was replaced. Resuming setup would be unsafe.')
    r['database_epoch']=e.config.get('bot_database_epoch')
    cp.write(e.work,JOURNAL,r)
    if e.profile=='traditional':
        _traditional_bots(e,r)
    if e.profile=='takp' and not e.config.get('takp_local_accounts'):
        mac.create_account(e,dict(username=args.get('username',''),password=args.get('password','')))


def _activate(e,r,point):
    if e.profile=='custom':
        e.write_config()
        matched_release.prepare_runtime(e)
        folder,build=triptych.build(e,e)
        plan,actions=triptych.plan_files(e,e,initial=True)
        if r['compile']:
            fresh=client_dll.compiler_status(e)['freshness']
            if fresh['installed']['state']=='current':
                dll='current'
            elif fresh['staged']['state']=='current':
                dll='deploy'
            else:
                raise ValueError('The DLL no longer matches this source. Resume to compile it again.')
        else:
            triptych.package_dll(e)
            dll='install package'
        return update._activate(e,e,folder,build,plan,actions,dll,point,initial=True)
    live=False
    if (e.work/'server/bin/world').exists():
        live=independent._live(e)
        if not live:
            raise ValueError('Unexpected deployment during setup. No installed server was replaced.')
    report=independent._activate(e,point,True,live,independent._quest_plan(e),initial=True)
    if e.profile=='traditional' and report['schema']['bots_version']!=independent.peq.BOTS_VERSION:
        raise ValueError('Traditional bot migrations did not reach the supported version')
    setup.scan(e,dict(allow_database_start=True),automatic=True)
    rows=setup.load(e)['rows']
    for key,row in rows.items():
        if row['state'] not in ('verified','optional') and not (key=='rules' and row['state']=='found'):
            raise ValueError('Review '+key+' before Play. '+row['detail'])
    cp.quiesce(e)
    return report


def _finish(e,r):
    report=r['verified']
    active=cp.read(e.work,cp.ACTIVE)
    if (not active or active.get('profile')!=e.profile or active.get('checkpoint')!=report['checkpoint']
            or active.get('source_commit')!=r['pins']['source'] or e.config.get('bot_database_epoch')!=r['database_epoch']):
        raise ValueError('The installed world changed before backup. Verify the profile before continuing.')
    cp.verify_files(e,active)
    cp.quiesce(e)
    # The first Custom install copies a complete build from staging. Do not
    # carry two identical sets of server programs into the recovery point.
    if e.profile=='custom':
        staged=cp.confined(e.work,'server/bin.staged')
        if staged.is_dir() and all(p.is_file() and not p.is_symlink() and
                active['installed'].get('server/bin/'+p.name)==su._digest(p,e.check_cancel)
                for p in staged.iterdir()):
            shutil.rmtree(staged)
    # A crash during the final copy must not force another compile or SQL import.
    ident=report['checkpoint']
    saved=cp.read(e.work,cp.ROOT+'/'+ident+'/manifest.json')
    if saved:
        cp.require_profile(saved,e.profile)
        if saved['id']!=ident:
            raise ValueError('Invalid first recovery point')
        cp.verify(e.work,saved,e.check_cancel)
    else:
        partial=cp.location(e.work,dict(format=1,id=ident,profile=e.profile)).parent
        if partial.exists():
            if cp.read(e.work,cp.PREVIOUS):
                raise ValueError('A different recovery point already exists')
            shutil.rmtree(partial)
        saved=cp.create(e,initial_id=ident)
    cp.write(e.work,cp.PREVIOUS,saved)
    cp.write(e.work,cp.REPORT,report)
    for name in ('source-download.zip','maps-download.zip','quests-download.zip','initial-seed.zip','takp-quests.zip','takp-maps.zip'):
        cp.confined(e.work,'incoming/'+name).unlink(missing_ok=True)
    stage=cp.confined(e.work,INPUT)
    if stage.exists() and cp.read(stage,'input.json',{}).get('token')==r['token']:
        for name in ('input.json','.owned'):
            cp.confined(stage,name).unlink(missing_ok=True)
        if not any(stage.iterdir()):
            stage.rmdir()
    message='Initial world verified. Your first recovery point is ready. Open Play for first login.'
    r.update(state='complete',finished=time.time(),message=message)
    r.pop('verified')
    cp.write(e.work,JOURNAL,r)
    return dict(state='complete',profile=e.profile,checkpoint=ident,message=message)


def run(e,args):
    if not supported(e) or args.get('__profile')!=e.profile or args.get('confirmed') is not True:
        raise ValueError('Confirm the active built-in world before starting')
    if e.server_running() or cp.confined(e.work,cp.PENDING).exists():
        raise ValueError('Stop the server and finish pending recovery before setup')
    s=status(e)
    if s['state'] not in ('staged','resume') or not s.get('token') or s['token']!=args.get('token'):
        raise ValueError('Build Initial World needs an empty profile and its selected client. Existing files are protected.')
    if e.profile=='takp' and not e.config.get('takp_local_accounts'):
        if (not re.fullmatch('[a-zA-Z0-9_]{1,19}',args.get('username',''))
                or not re.fullmatch('[!-~]{1,19}',args.get('password',''))):
            raise ValueError('Enter a local TAKP name and password, 1–19 characters each.')
    r=cp.read(e.work,JOURNAL)
    if not r:
        if not _empty(e):
            raise ValueError('This profile is no longer empty')
        r=dict(format=1,token=s['token'],pins=pins(e),profile=e.profile,state='running',
               compile=e.profile=='custom' and args.get('compile') is True,created=time.time())
        cp.write(e.work,JOURNAL,r)
    if e.profile=='custom' and r.get('phase')=='compiler' and args.get('compile') is False:
        r['compile']=False
    try:
        if 'verified' not in r:
            phase(e,r,'client','Checking the private client and local login settings')
            _client(e,r)
            phase(e,r,'source','Preparing the supported server source')
            _source(e)
            if r['compile']:
                freshness=client_dll.compiler_status(e)['freshness']
                if not any(freshness[k]['state']=='current' for k in ('staged','installed')):
                    phase(e,r,'compiler','Waiting for the Microsoft x86 client build')
                    return dict(state='compiler',message=r['message'])
            phase(e,r,'content','Preparing maps, quests, plugins and server assets')
            _content(e)
            phase(e,r,'database','Installing the verified fresh database')
            _database(e,r,args)
            phase(e,r,'build','Building and deploying the server')
            cp.space(e.work,cp.size(e.work,e.check_cancel)+3*GIB)
            identity=secrets.token_hex(16)
            report=_activate(e,r,dict(id=identity))
            report.update(time=time.time(),checkpoint=identity,initial=True)
            cp.write(e.work,cp.LAST,report)
            r['verified']=report
            cp.write(e.work,JOURNAL,r)
        phase(e,r,'backup','Saving and verifying the first recovery point')
        return _finish(e,r)
    except Paused:
        r.update(state='paused',message='Paused after a completed step. Resume to continue.')
        cp.write(e.work,JOURNAL,r)
        return dict(state='paused',message=r['message'])
    except Exception as exc:
        r.update(state='paused',message=str(exc)[:350])
        cp.write(e.work,JOURNAL,r)
        if isinstance(exc,ValueError):
            _reject_unusable_input(e,r)
        raise
