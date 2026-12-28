"""Offline-first, checkpointed updates for the two built-in non-Triptych worlds.

Never feed either world a Triptych SQL file, fresh seed, NMS overlay or DLL.
Keep the existing adapters as the authority for each server and client.
"""
from pathlib import Path
import os
import re
import shutil
import tempfile
import time

import client_addons
import content_baseline as baseline
import custom_deployment as files
import inventory_bridge
import modern_bot_bridge
import setup_workflow
import source_updates as su
import takp_build as tk
import takp_runtime as mac
import traditional_build as eq
import traditional_content as content
import traditional_runtime as peq
import world_checkpoint as cp


SERVERS = {'traditional': eq, 'takp': tk}
QUESTS = {
    'traditional': ('https://github.com/ProjectEQ/projecteqquests', '9ba36e4641b695b0120d08357808a683fb3e3995',
                    'e65cc175ca5eb5f4baf74d777765fcc0a851a2aa92356cb320c88e5882e98d2a'),
    'takp': (mac.QUESTS_REPOSITORY, mac.QUESTS_REVISION,
             'c9ca8950a906f2978924ceeea04b89dd932c519f4b1b31b9f4f1c1cc96e5569d'),
}
# Bound to the complete server input (excluding the separately guarded vendor checkout).
EQ_INPUT = '6642ea67d8135cef6b12d184db0865e832a3dca53d54dca9999941cc4d18fd55'
JOURNALS = ('run/traditional-deploy.json','run/traditional-stage.json','run/takp-binaries-swap.json',
            'run/takp-assets-swap.json','run/takp-quests-swap.json','run/takp-maps-swap.json',
            'run/source-update.json','backups/gameplay-rules-pending.json')


def supported(e):
    return (e.profile in SERVERS and getattr(e,'instance',e.profile) == e.profile
            and e.client_kind == ('takp' if e.profile == 'takp' else 'rof2'))


def revision(e):
    return SERVERS[e.profile].REVISION


def _record(e):
    record = cp.read(e.work, cp.ACTIVE)
    if record is not None:
        cp.require_profile(record, e.profile)
        if record.get('format') != 1 or not record.get('installed') or not record.get('source_commit'):
            raise ValueError('Incomplete update record. Check the saved deployment before proceeding.')
    return record or {}


def status(e):
    try:
        previous = cp.read(e.work, cp.PREVIOUS)
        if previous:
            cp.require_profile(previous,e.profile)
        active = _record(e)
        report = cp.read(e.work,cp.REPORT,{})
        if not report.get('schema'):
            last = cp.read(e.work,cp.LAST,{})
            if last and last.get('checkpoint') == active.get('checkpoint'):
                report = dict(last, **report, evidence_time=last.get('time'))
        return dict(target=revision(e), quests=QUESTS[e.profile][1], installed=active.get('source_commit'),
                    previous=(previous or {}).get('id'),created=(previous or {}).get('created'),
                    pending=cp.confined(e.work,cp.PENDING).exists(),report=report)
    except (OSError,ValueError,TypeError,KeyError) as error:
        return dict(pending=True,message=str(error))


def _source(e):
    """A local ZIP with the exact bytes qualifies just like a GitHub checkout."""
    root = cp.confined(e.work,'sources/current')
    if not root.exists():
        return False
    if e.profile == 'takp':
        try:
            tk.qualify_source(root,e.check_cancel)
            return True
        except ValueError:
            # Only a known pristine earlier TAKP tree can be replaced.
            marker = cp.read(e.work,'sources/current/trasc-source.json',{})
            legacy = {tree for (tree,_), (commit,_,_) in tk.DEPLOYED_RECIPES.items()
                      if commit == marker.get('commit') and commit != tk.REVISION}
            if not legacy:
                raise
            import hashlib
            tree = hashlib.sha256()
            for name,item in sorted(su.inventory(root,e.check_cancel).items()):
                tree.update(name.encode()+b'\0'+bytes.fromhex(item['sha256']))
            if tree.hexdigest() not in legacy:
                raise ValueError('Local TAKP source differs from the original. Keep your edits and review the source.')
            return False
    eq._guard_source(e)
    actual = eq._tree_sha(eq._inventory(root,e.check_cancel,source=True))
    if actual != EQ_INPUT:
        raise ValueError('Traditional server source has local changes. Review it before updating.')
    return True


def _binary(e, directory='server/bin'):
    if e.profile == 'takp':
        info = tk.record(e,directory)
        return (info.get('recipe_sha256') == tk.digest(tk.__file__)
                and info.get('source_tree_sha256') == tk.SOURCE_TREE_SHA256)
    info = peq._record(e,directory)
    # Deployment checks the source import identity as well as the bytes.
    # A staged receipt from another import must not send Resume straight
    # into a deploy that can never pass the source check.
    if directory == 'server/bin.staged' and not eq.status(e)['staged_valid']:
        return False
    return (info.get('recipe_identity') == eq._recipe_identity() and info.get('input_sha256') == EQ_INPUT
            and info.get('bot_creation_bridge') == modern_bot_bridge.metadata('traditional')
            and info.get('inventory_bridge') == inventory_bridge.metadata('traditional'))


def _live(e):
    if not _binary(e):
        return False
    receipt = cp.read(e.work,'server/bin/deployment.json',{})
    if receipt.get('profile') != e.profile:
        return False
    if e.profile == 'takp':
        return (receipt.get('source_commit') == tk.REVISION and receipt.get('database') == e.config['database']
                and receipt.get('seed_sha256') == tk.SEED_SHA256)
    return (inventory_bridge.deployed(e)
            and receipt.get('verification_sha256') == cp.read(e.work,'server/bin/build-info.json')['verification_sha256'])


def _database(e):
    if e.profile == 'traditional':
        return peq.qualify_database(e)
    mac.verify_database(e)
    return dict(database='Al’Kabor',player_bots='11 migrations verified',events='verified')


def _progress(e, phase, text):
    from world_update import progress
    progress(e,phase,text)


def _roster(e):
    # Compare stable keys, never counters, passwords or last-login timestamps.
    tables = set(e.mysql('SHOW TABLES;').splitlines()[1:])
    cols = {'account':'id,HEX(name)','character_data':'id,account_id,HEX(name)'}
    if e.profile == 'takp':
        cols['takp_bot_data'] = 'id,owner_character_id,HEX(name)'
        cols['tblLoginServerAccounts'] = 'LoginServerID,HEX(AccountName)'
    elif 'bot_data' in tables:
        cols['bot_data'] = 'bot_id,owner_id,HEX(name)'
    return {t:su.identity(e.mysql('SELECT '+fields+' FROM '+t+' ORDER BY 1;',timeout=120).splitlines()[1:])
            for t,fields in cols.items()}


def _rules(e):
    # TAKP requires notes on insert. Preserve the distinction between NULL
    # and an empty note, including tabs, quotes and newlines in user text.
    have_notes = len(e.mysql("SHOW COLUMNS FROM rule_values LIKE 'notes';").splitlines()) > 1
    notes = ',HEX(notes)' if have_notes else ''
    result = e.mysql('SELECT ruleset_id,HEX(rule_name),HEX(rule_value)'+notes+
                     ' FROM rule_values ORDER BY ruleset_id,rule_name;',timeout=120)
    rows = set()
    for line in result.splitlines()[1:]:
        row = tuple(line.split('\t'))
        if (len(row) != (4 if have_notes else 3) or not re.fullmatch(r'[0-9]+',row[0])
                or not re.fullmatch(r'(?:[A-F0-9]{2})+',row[1])
                or any(v != 'NULL' and not re.fullmatch(r'(?:[A-F0-9]{2})*',v) for v in row[2:])):
            raise ValueError('Invalid saved gameplay rule')
        rows.add(row)
    if not rows:
        raise ValueError('No saved gameplay rules found')
    return rows


def _restore_rules(e,missing):
    # Only use the validated hex rows captured in memory from this database.
    rows = sorted(missing)
    have_notes = len(rows[0]) == 4
    columns = 'ruleset_id,rule_name,rule_value' + (',notes' if have_notes else '')
    fields = 'rule_value=VALUES(rule_value)' + (',notes=VALUES(notes)' if have_notes else '')
    for pos in range(0,len(rows),100):
        tuples = []
        for row in rows[pos:pos+100]:
            encoded = ['NULL' if v == 'NULL' else "UNHEX('"+v+"')" for v in row[1:]]
            tuples.append('('+','.join([row[0],*encoded])+')')
        e.mysql('INSERT INTO rule_values ('+columns+') VALUES '+','.join(tuples)+
                ' ON DUPLICATE KEY UPDATE '+fields+';',timeout=120)


def _preserved(e, before, rules, *, after_boot=False):
    after = _roster(e)
    if any(after.get(k) != digest for k,digest in before.items()):
        raise ValueError('Character, account or bot roster changed unexpectedly')
    missing = rules.difference(_rules(e))
    if missing:
        if not after_boot:
            raise ValueError('Saved rule values changed unexpectedly')
        # World removes orphan rules during boot, even on a fully versioned
        # database. Keep the user's exact values after stopping the test
        # server, leave newly introduced rules alone, and read everything back.
        _restore_rules(e,missing)
        if rules.difference(_rules(e)):
            raise ValueError('Saved gameplay rules could not be verified after startup')
    return len(missing)


def _quest_cache(e):
    return cp.confined(e.work,'builds/world-'+QUESTS[e.profile][1][:12])


def _quest_target(e, live):
    """Verify the entire pinned snapshot. Reuse exact local content or a verified retry."""
    from engine import extract_archive
    repo, commit, expected = QUESTS[e.profile]
    if files.identity(live) == expected:
        return None,live
    cache = _quest_cache(e)
    folder = cache/'quests'
    if cache.exists():
        cached = baseline.inventory(e,folder)
        if files.identity(cached) != expected:
            raise ValueError('The cached quest snapshot changed. Remove the old build in World storage.')
        return folder,cached
    cp.space(e.work,256*1024**2)
    with tempfile.TemporaryDirectory(dir=cache.parent,prefix='quest-fetch-') as d:
        tmp = Path(d)
        archive = tmp/'quests.zip'
        info = e.github_download(repo,commit,archive)
        if info.get('commit') != commit:
            raise ValueError('Unexpected quest revision')
        content.validate_archive_members(archive)
        extract_archive(archive,tmp/'unpacked',limit=256*1024**2)
        root = content.content_root(tmp/'unpacked','quests')
        stage = tmp/'staged'
        content.prepare_content(e,root,'quests',stage/'quests',{})
        entries = baseline.inventory(e,stage/'quests')
        if files.identity(entries) != expected:
            raise ValueError('Downloaded quest files do not match the reviewed snapshot')
        (stage/'sources/current').mkdir(parents=True)
        cp.write(stage,'sources/current/trasc-source.json',dict(info,profile=e.profile))
        os.replace(stage,cache)
    return folder,entries


def _quest_plan(e):
    root = cp.confined(e.work,'server/quests')
    live = baseline.inventory(e,root)
    marker = mac.MARKER if e.profile == 'takp' else content.MARKER
    metadata = cp.read(e.work,'server/quests/'+marker,{})
    repo,commit,expected = QUESTS[e.profile]
    base = {}
    if metadata.get('baseline_sha256'):
        baseline.inspect(e,root,'quests',metadata)
        base = files.read(e,root/baseline.NAME)['entries']
    if metadata.get('repo') and metadata['repo'].rstrip('/').removesuffix('.git').lower() != repo.lower():
        raise ValueError('This world uses a different quest repository. Your scripts were left intact.')
    # The signed-off content tree is already known, even when a player
    # added or edited local scripts. No download is needed to keep them.
    if base and files.identity(base) == expected:
        folder,desired = None,base
    else:
        folder,desired = _quest_target(e,live)
    counts = {}
    retained = []
    changes = {}
    for name in sorted(set(live) | set(desired) | set(base)):
        existing, new, original = live.get(name),desired.get(name),base.get(name)
        group = name.split('/')[0] if name.startswith(('plugins/','lua_modules/')) else 'quests'
        if existing == new:
            state = 'verified'
        elif not base or existing != original:
            state = 'preserved'
            retained.append(name)
        else:
            state = 'installed' if new else 'removed'
            changes[name] = new
        row = counts.setdefault(group,{})
        row[state] = row.get(state,0)+1
    # Never adopt arbitrary legacy bytes as the supplier baseline.
    if changes and not folder:
        raise ValueError('Missing checked quest inputs')
    return dict(root=root,folder=folder,live=live,desired=desired,marker=marker,counts=counts,
                retained=retained,changes=changes,managed=bool(base) or live == desired)


def _install_quests(e, plan):
    root = plan['root']
    expected = dict(plan['live'])
    for name,new in plan['changes'].items():
        e.check_cancel()
        dest = cp.confined(root,name)
        old = expected.get(name)
        if (su._digest(dest,e.check_cancel) if dest.exists() else None) != (old or {}).get('sha256'):
            raise ValueError('Quest changed during update: '+name)
        if new:
            dest.parent.mkdir(parents=True,exist_ok=True)
            with cp.confined(plan['folder'],name).open('rb') as source, dest.open('wb') as out:
                shutil.copyfileobj(source,out)
            expected[name]=new
        else:
            dest.unlink()
            del expected[name]
    if baseline.inventory(e,root) != expected:
        raise ValueError('Installed scripts failed read-back verification')
    if plan['managed'] and plan['changes']:
        repo,commit,_ = QUESTS[e.profile]
        metadata = dict(profile=e.profile,kind='quests',repo=repo,commit=commit,ref=commit,imported=time.time())
        baseline.capture(e,root,'quests',metadata,entries=plan['desired'])
        cp.write(root,plan['marker'],metadata)
    return files.identity(expected)


def _client(e, *, initial=False):
    client = e._local_client(required=False)
    if not client:
        return {},None
    # Generate once, compare before installing, and refuse to overwrite local
    # edits even on a first update with no previous export receipt.
    prior = cp.read(e.work,'logs/client-data-sync.json',{}).get('sha256',{})
    locked = set(client_addons.policy(e)['locked'])
    if initial and locked:
        raise ValueError('This fresh profile already contains client locks')
    exports = e.prepare_client({}) if initial else e._export_client_data()
    if not exports.get('database_fingerprint'):
        raise ValueError('Could not verify the database used for the client export')
    changes = e._client_data_changes(client)
    expected = {}
    for path,source in changes.items():
        relative = path.relative_to(e.work).as_posix()
        path = cp.confined(e.work,relative)
        desired = exports['sha256'][source.name]
        old = su._digest(path,e.check_cancel) if path.is_file() else None
        if path.relative_to(client).as_posix().casefold() in locked:
            raise ValueError('Generated client file is locked. Review '+relative)
        if old is not None and old not in (desired,prior.get(source.name)):
            raise ValueError('Local client data differs from the last export. Review '+relative)
        expected[relative] = desired
    result = exports if initial else e.export_client({},prepared=exports)
    if (not result.get('local_client_synced') or result['copied_files'] != len(expected)
            or len(expected) != (2 if e.profile=='takp' else 8)):
        raise ValueError('The client export was incomplete')
    cp.verify_files(e,{'installed':expected})
    return expected,exports['database_fingerprint']


def _asset_digest(e):
    assets = cp.confined(e.work,'server/assets')
    required = mac.ASSETS if e.profile == 'takp' else peq.REQUIRED_ASSETS
    result = {}
    for name in required:
        item = cp.confined(assets,name)
        if not item.is_file() or not item.stat().st_size:
            raise ValueError('Incomplete opcode assets: '+name)
        result[name] = su._digest(item,e.check_cancel)
    return result


def _check(e):
    if not supported(e):
        raise ValueError('Select the built-in Traditional EQEmu or TAKP world')
    if not e.config.get('database_imported') or not cp.confined(e.work,'database/mysql').is_dir():
        raise ValueError('Finish setup of this world first. No database was imported.')
    if (cp.confined(e.work,cp.PENDING).exists() or any(cp.confined(e.work,p).exists() for p in JOURNALS)
            or getattr(e,'source_recovery_error','') or getattr(e,'traditional_recovery_error','')):
        raise ValueError('Finish pending recovery for this profile before updating')
    previous = cp.read(e.work,cp.PREVIOUS)
    if previous:
        cp.require_profile(previous,e.profile)
    if e.profile == 'takp':
        if not e.config.get('takp_database_initialized') or not mac._component(e,'maps')['imported']:
            raise ValueError('Finish the TAKP database and map setup first')
    elif not cp.confined(e.work,'maps/base').is_dir():
        raise ValueError('Complete Traditional map setup first')
    return _live(e)


def _current(e, record):
    if (record.get('source_commit') != revision(e) or record.get('quest_commit') != QUESTS[e.profile][1]
            or record.get('database') != e.config['database']
            or record.get('epoch') != setup_workflow._epoch(e)
            or record.get('database_epoch') != e.config.get('bot_database_epoch')
            or bool(record.get('client')) != bool(e._local_client(required=False))):
        return False
    if files.identity(baseline.inventory(e,cp.confined(e.work,'server/quests'))) != record.get('quests_hash'):
        return False
    if _asset_digest(e) != record.get('assets'):
        return False
    try:
        cp.verify_files(e,record)
    except ValueError:
        # Re-evaluate against the actual deployment and export receipts.
        # The copy step still refuses unmanaged edits and locked files.
        return False
    e.ensure_db(existing_only=True)
    if record.get('schema') != _database(e):
        return False
    return not record.get('client') or record['client'] == setup_workflow.client_fingerprint(e)


def validate_restored(e):
    # Older deployments may use an earlier approved recipe. Verify their own
    # binding, without running an update or importing a fresh seed.
    if e.profile == 'takp':
        tk.record(e,'server/bin')
    else:
        peq._record(e)
    _database(e)
    active = _record(e)
    if active:
        if active.get('database') != e.config.get('database'):
            raise ValueError('The restored database belongs to a different deployment')
        cp.verify_files(e,active)


def _activate(e,point,have_source,live,plan, *, initial=False):
    if not have_source:
        _progress(e,'source','Installing the qualified server source')
        server = SERVERS[e.profile]
        e.import_source(dict(url=server.REPOSITORY,ref=server.REVISION))
        if not _source(e):
            raise ValueError('Could not verify the new server source')
        live=False
    _progress(e,'scripts','Syncing quests and helpers while preserving local edits')
    quests_hash = _install_quests(e,plan)
    e.ensure_db(existing_only=True)
    roster = _roster(e)
    rules = _rules(e)
    build = 'reused deployment'
    if not live:
        try:
            ready = _binary(e,'server/bin.staged')
        except (ValueError,OSError,KeyError):
            ready = False
        if ready:
            build = 'reused staged build'
        else:
            build = 'built'
            _progress(e,'build','Building the nine server programs')
            e.build({})
        _progress(e,'deploy','Deploying the checked server and verifying database compatibility')
        e.deploy({})
    else:
        e.sync_content({})
        if e.profile == 'traditional':
            # A matching binary may already be in place on an older PEQ
            # database. Advance through the server's own migration path.
            versions = peq.qualify_database(e,allow_pending=True)
            if versions['version'] < peq.DATABASE_VERSION or versions['bots_version'] not in (0,peq.BOTS_VERSION):
                peq.write_config(e)
                peq.qualify_database(e,migrate=True,database_backup=e.backup_database({})['file'])
    if not _live(e):
        raise ValueError('Deployment failed verification against the selected server')
    _progress(e,'database','Checking the local database, saved rules and bot roster')
    schema = _database(e)
    _preserved(e,roster,rules)
    assets = _asset_digest(e)
    _progress(e,'client','Regenerating and verifying local client data')
    installed,client = _client(e,initial=True) if initial else _client(e)
    exported = len(installed)
    for name in ('build-info.json','deployment.json',*SERVERS[e.profile].BINARIES):
        path = 'server/bin/'+name
        installed[path] = su._digest(cp.confined(e.work,path),e.check_cancel)
    record = dict(format=1,profile=e.profile,source_commit=revision(e),quest_commit=QUESTS[e.profile][1],
                  epoch=setup_workflow._epoch(e),database_epoch=e.config.get('bot_database_epoch'),
                  database=e.config['database'],quests_hash=quests_hash,assets=assets,installed=installed,
                  client=client,schema=schema,checkpoint=point['id'],created=time.time())
    _progress(e,'startup','Starting and checking the local game server')
    started = e.start({})
    if not started.get('endpoint') or not e.server_running():
        raise ValueError('Local server startup failed')
    if not e.stop({}).get('clean_shutdown'):
        raise ValueError('The test server did not shut down cleanly')
    e.ensure_db(existing_only=True)
    restored_rules = _preserved(e,roster,rules,after_boot=True)
    if not _current(e,record) or not _live(e):
        raise ValueError('Server or client verification changed during startup')
    checks = ['server','database','scripts','opcodes','bots','rules']
    if client:
        checks.append('client_data')
    # The first installer performs the complete Setup scan after activating
    # this record. Avoid hashing the same quest and server files twice.
    if not initial:
        setup_workflow.scan(e,dict(checks=checks,allow_database_start=True),automatic=True)
    cp.quiesce(e)
    # Modified scripts must be durable too, but have their own baseline
    # for future comparisons and remain editable between updates.
    changed = dict(installed)
    removed = []
    for name,new in plan['changes'].items():
        path = cp.confined(plan['root'],name)
        if new:
            changed[path.relative_to(e.work).as_posix()] = new['sha256']
        else:
            removed.append(path)
    if plan['changes']:
        for name in (baseline.NAME,plan['marker']):
            path = cp.confined(plan['root'],name)
            changed[path.relative_to(e.work).as_posix()] = su._digest(path,e.check_cancel)
    cp.flush_installed(e,dict(installed=changed),removed)
    cp.write(e.work,cp.ACTIVE,record)
    retained = plan['retained']
    return dict(status='review' if retained else 'verified',active=revision(e),build=build,
                startup='started and stopped cleanly',schema=schema,quest_commit=record['quest_commit'],
                counts=plan['counts'],preserved=retained[:100],preserved_count=len(retained),
                exported=exported,server_only=not client,opcodes=len(assets),
                rules_restored=restored_rules,
                preservation='Accounts, characters, bot roster and saved rules verified'
                    + (' · '+str(restored_rules)+' saved rules reinstated after the startup test' if restored_rules else ''),
                message=('Updated and verified. Review '+str(len(retained))+' preserved local script differences.'
                         if retained else 'World updated and verified. Ready to play.' if client
                         else 'Server updated and verified. No local client was imported.'))


def update(e,args):
    from world_update import _transaction,_cleanup_committed
    if args.get('__profile',e.profile) != e.profile:
        raise ValueError('Profile changed. Reopen Updates.')
    live = _check(e)
    record = _record(e)
    _progress(e,'preflight','Checking this profile, free space and existing server files')
    try:
        have_source = _source(e)
        if e.server_running():
            cp.quiesce(e)
        if live and have_source and _current(e,record):
            previous = cp.read(e.work,cp.LAST,{})
            if previous.get('checkpoint') == record.get('checkpoint'):
                report = dict(previous,status='review' if previous.get('preserved_count') else 'current',
                              time=time.time(),message='Up to date. Verified locally without downloading or rebuilding.')
                cp.write(e.work,cp.REPORT,report)
                return report
        cp.space(e.work,cp.size(e.work,e.check_cancel) + (0 if live and have_source else 4*1024**3))
        _progress(e,'preflight','Comparing pinned quests, plugins and Lua files')
        plan = _quest_plan(e)
    except Exception as error:
        cp.write(e.work,cp.REPORT,dict(status='stopped',message=str(error)[:500],time=time.time()))
        raise
    report = _transaction(e,lambda point:_activate(e,point,have_source,live,plan),'update')
    try:
        _cleanup_committed(e,report,False)
    except (ValueError,OSError) as error:
        e.log('Storage cleanup deferred: '+str(error))
    return report
