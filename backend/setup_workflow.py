"""Durable, profile-local setup evidence and reviewed, resumable work.

Inspection never imports a seed, migrates SQL, resets rules, creates accounts,
or installs bots. File presence is deliberately different from verification.
Long operations run in Engine's worker, independent of the WebView lifecycle.
"""
import copy
import client_identity
import hashlib
import json
from pathlib import Path
import re
import secrets
import shutil
import stat
import zipfile
import time
import threading
import subprocess

import custom_deployment as dep
import opcode_support
import update_checklist as checklist
import world_checkpoint as checkpoint

LOCK = threading.RLock()
LEDGER = 'setup-progress.json'
CHECKS = {
    'server': ('server', 'Server binaries', 'matched-update-check'),
    'database': ('imports', 'Database schema', 'database-deployment'),
    'maps': ('imports', 'World maps', 'maps-git'),
    'scripts': ('server', 'Quests, plugins and Lua modules', 'quest-scan'),
    'opcodes': ('server', 'Opcodes & patches', 'opcode-scan'),
    'client_files': ('imports', 'Owned client files', 'client-import'),
    'client_data': ('client', 'Generated client data', 'client-prepare'),
    'compatibility': ('client', 'Client/server compatibility', 'client-spellbook-check'),
    'connection': ('client', 'Local connection settings', 'client-connection-reload'),
    'account': ('account', 'Local login account', 'takp-create-account'),
    'bots': ('server', 'Offline companion support', 'bots'),
    'rules': ('server', 'Saved gameplay rules', 'gameplay'),
}
ALL = set(CHECKS)
MUTATIONS = {
    'import_source': {'scripts','opcodes'}, 'source_update_apply': {'scripts','opcodes'},
    'build': set(), 'build_update': set(),
    'deploy': {'server','scripts','opcodes','database','client_data','compatibility','bots','rules','connection'},
    'deploy_update': {'server','scripts','opcodes','database','client_data','compatibility','bots','rules','connection'},
    'matched_release_apply': ALL - {'maps','client_files','account'},
    'setup_matched_install': ALL - {'maps','client_files','account'},
    'import_database': {'database','client_data','account','rules','bots'},
    'restore_database': {'database','client_data','account','rules','bots'},
    'import_maps': {'maps'}, 'fix_nektulos': {'maps'}, 'revert_nektulos': {'maps'},
    'import_client_zip': {'client_files','client_data','compatibility','connection'},
    'prepare_client': {'client_files','client_data','connection'},
    'export_client': {'client_data'}, 'client_dll_deploy': {'compatibility'},
    'client_spellbook_apply': {'compatibility','client_files'},
    'client_spellbook_restore': {'compatibility','client_files'},
    'client_4gb_apply': {'client_files','compatibility'},
    'client_4gb_restore': {'client_files','compatibility'},
    'client_host_save': {'connection'}, 'client_host_restore': {'connection'},
    'quest_sync_apply': {'scripts'}, 'import_content': {'scripts','maps','opcodes'},
    'opcode_apply': {'opcodes'}, 'opcode_restore': {'opcodes'},
    'save_gameplay': {'rules'}, 'era_apply': {'rules','client_data'},
    'era_restore': {'rules','client_data'}, 'network': {'connection'},
    'takp_setup': {'scripts','maps','opcodes'}, 'takp_initialize_database': {'database','bots','account'},
    'takp_create_account': {'account'}, 'bots_storage_enable': {'bots'},
    'player_restore': {'account','bots'}, 'sql': {'database','client_data','rules','bots','account'},
    'spire_apply': {'client_data'}, 'edit_file': ALL,
    'rollback': {'server','scripts','opcodes','database','compatibility','bots'},
    'lon_data_apply': {'scripts'},
    'stop': {'database','rules','bots'},
}
WATCHES = {
    'server': ['server/bin/build-info.json','server/bin/world','server/bin/zone','logs/matched-release.json'],
    'database': ['server/bin/build-info.json','logs/matched-release.json'],
    'maps': ['maps/.trasc-maps-import.json','maps/.trasc-takp-content.json','run/maps-import-pending.json'],
    'scripts': ['logs/matched-release.json','sources/current/trasc-source.json','server/eqemu_config.json'],
    'opcodes': ['logs/matched-release.json','sources/current/trasc-source.json','server/bin/build-info.json',
                'server/eqemu_config.json','eqemu_config.json','server/login.json'],
    'client_files': ['client/current/eqgame.exe'],
    'client_data': ['logs/client-data-sync.json','client/current/spells_us.txt','client/current/dbstr_us.txt',
                    'client/current/SkillCaps.txt','client/current/BaseData.txt','client/current/Resources/spells_us.txt',
                    'client/current/Resources/dbstr_us.txt','client/current/Resources/SkillCaps.txt','client/current/Resources/BaseData.txt'],
    'compatibility': ['client/current/eqgame.exe','client/current/dinput8.dll','logs/client-dll-deploy.json','server/bin/world'],
    'connection': ['client/current/eqhost.txt','server/eqemu_config.json'],
    'account': ['server/login.json'], 'bots': ['server/bin/build-info.json'], 'rules': [],
}


def _read(engine, relative, fallback=None):
    path = dep.confined(engine, engine.work / relative)
    if not path.exists():
        return copy.deepcopy(fallback)
    if not path.is_file() or path.stat().st_size > 8 * 1024 * 1024:
        raise ValueError('Invalid setup evidence: ' + relative)
    return json.loads(path.read_text())


def _epoch(engine):
    return engine.config.get('setup_restore_epoch', engine.config.get('bot_database_epoch', 'installed'))


def _new(engine):
    return {'format': 1, 'profile': engine.profile, 'epoch': _epoch(engine), 'rows': {},
            'events': [], 'revision': 0, 'origin': 'restored' if engine.config.get('setup_restored_at') else 'installed',
            'restored_at': engine.config.get('setup_restored_at'), 'plan': None}


def load(engine):
    record = _read(engine, LEDGER, {})
    if not isinstance(record, dict) or record.get('format') != 1 or record.get('profile') != engine.profile or record.get('epoch') != _epoch(engine):
        return _new(engine)
    if not isinstance(record.get('rows'), dict) or not isinstance(record.get('events'), list):
        raise ValueError('Invalid setup progress; run a new setup check')
    return record


def _save(engine, record):
    record['revision'] = record.get('revision', 0) + 1
    dep.atomic(engine, engine.work / LEDGER, record)


def _event(record, text, state='complete'):
    record['events'] = (record.get('events', []) + [{'at': time.time(), 'text': text, 'state': state}])[-40:]


def _split_legacy_check(record):
    """A combined failure cannot tell us whether any quest actually differs."""
    rows = record['rows']
    old = rows.get('scripts')
    if not isinstance(old, dict) or old.get('label') != 'Quests, plugins and opcodes':
        return False
    old['label'] = CHECKS['scripts'][1]
    if old.get('state') == 'verified':
        old['detail'] = 'Scripts passed the previous combined check. Verify opcodes separately.'
    else:
        old.update(state='stale', recheck_with_opcodes=True,
                   detail='The previous check included opcodes. Check again to verify scripts separately.')
    rows.setdefault('opcodes', _row('opcodes', 'stale',
                    'Opcodes now have a separate check. Review the patch and opcode files for this world.'))
    return True


def initialize(engine):
    with LOCK:
        try:
            record = load(engine)
        except (ValueError, OSError, TypeError):
            record = _new(engine)
            _event(record, 'Saved verification could not be read. Run a fresh setup check.', 'attention')
            _save(engine, record)
        changed = _split_legacy_check(record)
        plan = record.get('plan') or {}
        if record.get('checking') or plan.get('state') == 'running':
            record['checking'] = False
            if plan.get('state') == 'running':
                record['plan']['state'] = 'interrupted'
            for row in record['rows'].values():
                if row['state'] == 'verifying':
                    row.update(state='stale', detail='Check interrupted. Check again before continuing.')
            _event(record, 'Interrupted work retained. Review remaining tasks before resuming.', 'attention')
            changed = True
        if changed:
            _save(engine, record)


def _signature(engine, key, opcode_paths=None):
    values = []
    # Resolve Windows names exactly as the exporter does, including
    # differently cased Resources folders. Scan a large client directory at
    # most once per check when the expected spellings are absent.
    directory_names = {}
    def existing(parent, name):
        if (parent / name).exists() or not parent.is_dir():
            return parent / name
        if parent not in directory_names:
            index = {}
            watched = {name.casefold() for relative in paths for name in Path(relative).parts[2:]}
            for item in parent.iterdir():
                folded = item.name.casefold()
                if folded in watched:
                    index.setdefault(folded, []).append(item)
            directory_names[parent] = index
        matches = directory_names[parent].get(name.casefold(), [])
        return matches[0] if len(matches) == 1 else parent / name
    paths = WATCHES[key]
    if (engine.profile == 'custom' and (engine.work/checkpoint.ACTIVE).exists()
            and key in ('server','database','scripts','opcodes','client_files','compatibility','client_data','maps')):
        paths = [x for x in paths if x != 'logs/matched-release.json'] + [checkpoint.ACTIVE]
    import client_identity
    if client_identity.alternate(engine) and key in ('client_files', 'client_data', 'compatibility', 'connection'):
        paths = ['client/current/trasc-client.json', 'client/hailstone-assets/trasc-assets.json']
        if key == 'client_files':
            paths += ['client/current/' + name for name in ('eqgame.exe', 'hailstone.exe', 'hailstone')]
        if key == 'compatibility':
            paths += ['server/patch_RoF2.conf', 'server/assets/patches/patch_RoF2.conf', 'server/bin/world']
        if key == 'connection' and client_identity.kind(engine) == 'hailstone':
            receipt = client_identity._receipt(engine, engine.work/'client/current/trasc-client.json')
            assets, _ = client_identity._asset_location(engine, receipt)
            name = receipt.get('host_file', 'eqhost.txt')
            if assets and isinstance(name, str) and name.casefold() == 'eqhost.txt':
                paths += [str((assets/name).relative_to(engine.work))]
    if key == 'opcodes' and opcode_paths is not None:
        # The verified scan records its exact sources and destinations. Treat
        # even this small list as untrusted after a backup has been restored.
        if not isinstance(opcode_paths, list) or not 1 <= len(opcode_paths) <= 160:
            raise ValueError('Check opcode files again to refresh their saved paths.')
        for relative in opcode_paths:
            if relative == '.' or len(dep.name(relative)) > 1024 or len(Path(relative).parts) > 64:
                raise ValueError('Invalid saved opcode path. Check opcode files again.')
            path = Path(relative)
            source = relative == 'sources/current' or relative.startswith('sources/current/')
            target = len(path.parts) == 1 or relative.startswith(('server/', 'builds/matched-'))
            if not source and not (target and opcode_support.is_opcode(path.name)):
                raise ValueError('Unexpected saved opcode location. Check opcode files again.')
        paths = paths + sorted(set(opcode_paths))
    if key == 'compatibility' and engine.profile == 'takp':
        from takp_client import PATCHES
        paths = paths + ['client/current/' + name for name in PATCHES]
    for relative in paths:
        path = dep.confined(engine, engine.work / relative, key == 'opcodes' and relative.startswith('server/') and relative not in WATCHES[key])
        if relative.startswith('client/current/') and not path.exists():
            path = dep.confined(engine, engine.work / 'client/current')
            for name in Path(relative).parts[2:]:
                path = dep.confined(engine, existing(path, name))
        try:
            info = path.stat()
            # Launch rewrites these two small generated configs on every start.
            # A byte-identical rewrite must not invalidate the preceding live scan.
            if relative in ('server/eqemu_config.json', 'eqemu_config.json', 'server/login.json') and info.st_size <= 1024**2 and stat.S_ISREG(info.st_mode):
                values.append([relative, hashlib.sha256(path.read_bytes()).hexdigest()])
            else:
                values.append([relative, info.st_size, info.st_mtime_ns, info.st_ctime_ns])
        except FileNotFoundError:
            values.append([relative, None])
    return hashlib.sha256(json.dumps(values).encode()).hexdigest()


def _row(key, state, detail, **more):
    group, label, target = CHECKS[key]
    result = dict(id=key, group=group, label=label, target=target, state=state, detail=detail)
    result.update(more)
    return result


def status(engine):
    with LOCK:
        try:
            record = load(engine)
            _split_legacy_check(record)
            for key, row in record['rows'].items():
                if key not in CHECKS or row['state'] != 'verified':
                    continue
                try:
                    if key == 'opcodes' and not row.get('watch_paths'):
                        row.update(state='stale', detail='Check opcodes again to verify the current files.')
                        continue
                    unchanged = row.get('signature') == _signature(engine, key, row.get('watch_paths'))
                except (OSError, ValueError) as error:
                    row.update(state='attention', detail=str(error))
                    continue
                if not unchanged:
                    row.update(state='stale', detail='A relevant file changed after verification. Choose Verify in Setup.')
        except (OSError, ValueError, TypeError, KeyError) as error:
            record = _new(engine)
            record['error'] = str(error)
        for key in CHECKS:
            if key not in record['rows']:
                found = _detected(engine, key)
                record['rows'][key] = _row(key, 'found' if found else 'pending',
                    'Found on this device; not verified yet.' if found else 'Not configured or not yet checked.')
        record['rows'] = [record['rows'][key] for key in CHECKS]
        record['verified'] = sum(row['state'] == 'verified' for row in record['rows'])
        # Traditional's compatibility row becomes optional only after the local
        # client checks have actually run. Missing files still block launch.
        record['required'] = sum(row['state'] != 'optional' for row in record['rows'])
        record['first_login'] = [row['label'] for row in record['rows'] if row['state'] == 'optional']
        record['ready'] = all(row['state'] in ('verified','optional') for row in record['rows'])
        record['device_check'] = 'World entry and companion summoning require an in-game check.'
        return record


def _detected(engine, key):
    if key == 'opcodes':
        return any((engine.work / path).is_file() for path in (
            'server/patch_RoF2.conf', 'server/assets/patches/patch_RoF2.conf', 'server/assets/patches/patch_Mac.conf'))
    paths = {'server':'server/bin/world','database':'database/mysql','maps':'maps',
             'scripts':'server/quests','client_files':'client/current/trasc-client.json',
             'client_data':'logs/client-data-sync.json','compatibility':'client/current/eqgame.exe',
             'connection':'client/current/eqhost.txt','account':'database/mysql','bots':'server/bin/world','rules':'database/mysql'}
    return (engine.work / paths[key]).exists()


def affected(operation, args=None):
    if operation == 'sql' and not (args or {}).get('write'):
        return set()
    if operation == 'import_content':
        kind = (args or {}).get('kind')
        if kind in ('assets', 'maps'):
            return {'opcodes'} if kind == 'assets' else {'maps'}
        if kind in ('quests', 'plugins', 'lua_modules'):
            return {'scripts'}
    return MUTATIONS.get(operation, set())


def invalidate(engine, operation, args=None):
    keys = affected(operation, args)
    if not keys:
        return
    with LOCK:
        record = load(engine)
        for key in keys:
            previous = record['rows'].get(key)
            if previous:
                previous.update(state='stale', detail='Work is changing this component; verification will follow.')
        record.pop('device_checks', None)
        plan = record.get('plan') or {}
        # Stopping the server and repairing opcodes must not lose unfinished
        # import/export steps. Prior approvals are invalid after a repair.
        if operation in ('opcode_apply', 'opcode_restore') and plan.get('state') == 'reviewed':
            plan.update(state='interrupted', error='Opcode files may have changed. Review remaining work again.')
        resumable = operation in ('stop','opcode_apply','opcode_restore') and plan.get('state') in ('interrupted','paused')
        if plan.get('state') != 'running' and not resumable:
            record['plan'] = None
        _event(record, operation.replace('_',' ') + ' started', 'running')
        _save(engine, record)


def operation_finished(engine, operation, args=None, error=None):
    if operation == 'opcode_scan' and not error:
        scan(engine, {'checks': ['opcodes'], 'allow_database_start': False}, automatic=True)
        return
    if operation == 'start' and not error:
        changed = [row['id'] for row in status(engine)['rows']
                   if row['id'] in ('scripts', 'opcodes', 'connection') and row['state'] == 'stale']
        if changed:
            scan(engine, {'checks': changed, 'allow_database_start': False}, automatic=True)
        return
    keys = affected(operation, args)
    if not keys:
        return
    with LOCK:
        record = load(engine)
        _event(record, operation.replace('_',' ') + (' failed: ' + str(error) if error else ' completed'), 'attention' if error else 'complete')
        _save(engine, record)
    if not error:
        scan(engine, {'checks': sorted(keys), 'allow_database_start': False}, automatic=True)


def _database_ready(engine, allow_start):
    if not engine.config.get('database_imported'):
        raise ValueError('Choose the database for a fresh installation. Existing databases are never replaced by a check.')
    if engine.server_running():
        raise ValueError('Stop the server for a consistent database and companion check. The game has not been stopped.')
    if not getattr(engine, 'db', None) or engine.db.poll() is not None:
        if not allow_start:
            raise ValueError('Choose Verify in Setup to open the existing database and check this task.')
        engine.ensure_db(existing_only=True)


def client_fingerprint(engine):
    """Read database content relevant to the exporter, not changing player rows."""
    names = ['spells_new','skill_caps'] if engine.profile == 'takp' else ['spells_new','skill_caps','base_data','db_str']
    lines = engine.mysql('CHECKSUM TABLE ' + ','.join('`'+n+'`' for n in names) + ' EXTENDED;', timeout=180).splitlines()[1:]
    values = [line.split('\t') for line in lines]
    if len(values) != len(names) or any(len(v) != 2 or not v[1].isdigit() for v in values):
        raise ValueError('Database export inputs could not be fingerprinted')
    return hashlib.sha256(json.dumps([engine.profile, engine.config.get('database'), _epoch(engine), values]).encode()).hexdigest()


def export_fingerprint(engine):
    try:
        if engine.server_running():
            return None
        return client_fingerprint(engine)
    except (OSError, ValueError, AttributeError, KeyError, subprocess.TimeoutExpired):
        return None  # Older databases remain usable; an unknown result is never green.


def _matched(engine):
    current = checkpoint.active(engine)
    if current:
        checkpoint.validate_binding(engine, current)
        return current
    receipt = _read(engine, 'logs/matched-release.json', {})
    if not isinstance(receipt, dict) or not isinstance(receipt.get('installed'), dict) or not receipt['installed']:
        return None
    return receipt


def _matched_files(engine, key):
    receipt = _matched(engine)
    if not receipt:
        return None
    count = 0
    for relative, digest in receipt['installed'].items():
        binary = relative.startswith('server/bin/')
        client = relative.startswith('client/')
        if (key == 'server' and not binary) or (key == 'scripts' and (
                binary or client or (relative.startswith('server/') and opcode_support.is_opcode(Path(relative).name)))):
            continue
        engine.check_cancel()
        path = dep.confined(engine, engine.work / relative)
        if not re.fullmatch('[0-9a-f]{64}', str(digest)) or not path.is_file() or dep.digest(path, engine.check_cancel) != digest:
            label = 'active world' if receipt.get('checks') else 'matched release'
            return _row(key, 'attention', 'Installed file differs from the '+label+': '+relative+'. Review local edits before replacing it.')
        count += 1
    if not count:
        raise ValueError('No complete installed-file inventory is available')
    return _row(key, 'verified', str(count)+' files match the installed release '+str(receipt.get('source_commit',''))[:12]+'.', release=receipt.get('source_commit'))


def _check(engine, key, allow_start, args):
    import client_identity
    if client_identity.alternate(engine) and key in ('client_files', 'client_data', 'connection', 'compatibility'):
        identity = client_identity.inspect(engine) if key == 'client_files' else client_identity.summary(engine)
        target = 'prepare-hailstone' if key == 'connection' and identity['kind'] == 'hailstone' else 'inspect-client'
        if key == 'client_files':
            passed = identity['verification'] == 'recognized'
            return _row(key, 'verified' if passed else 'attention', identity['message'], target=target)
        if identity['kind'] == 'hailstone':
            if key == 'client_data' and identity['assets_present']:
                return _row(key, 'verified', 'Owned game assets are installed for Hailstone.', target=target)
            if key == 'connection' and identity['prepared']:
                return _row(key, 'verified', 'Hailstone game assets contain this profile’s local login endpoint.', target=target)
            if key == 'compatibility' and identity['launch_supported']:
                patches = ('server/patch_RoF2.conf', 'server/assets/patches/patch_RoF2.conf')
                if any((engine.work/path).is_file() for path in patches):
                    return _row(key, 'optional', 'RoF2 server opcode map found. Confirm Hailstone login and any custom server features in game.', target=target)
                return _row(key, 'attention', 'Install the matching RoF2 server assets and inspect its opcode map.', target=target)
        return _row(key, 'attention', identity['message'], target=target)
    if key == 'server':
        matched = _matched_files(engine, key) if engine.profile == 'custom' else None
        if matched:
            return matched
        info = _read(engine, 'server/bin/build-info.json', {})
        # Verify the installed deployment, even if the source was subsequently
        # archived. TAKP records both the qualified revision and the build input
        # fingerprint. The former excludes executable bits and cannot be used
        # in place of the latter.
        field = 'source_tree_sha256' if engine.profile == 'custom' else 'input_sha256'
        source = {'tree_sha256': info.get(field), 'revision': (info.get('source') or {}).get('commit')}
        result = checklist._build(engine, 'server/bin', source)
        return _row(key, 'verified' if result['state'] == 'current' else 'attention', result['detail'], release=result.get('revision'))
    if key == 'maps':
        result = checklist._maps(engine)
        if engine.profile == 'custom' and result['state'] == 'review' and not (engine.work/'run/maps-import-pending.json').exists():
            import content_baseline, source_updates
            record = checkpoint.active(engine)
            if (record and record.get('local_maps') and (engine.work/'maps/base').is_dir()
                    and not (engine.work/'maps'/content_baseline.MAPS_MARKER).exists()
                    and source_updates.identity(content_baseline.inventory(engine, engine.work/'maps')) == record['local_maps']):
                return _row(key, 'verified', 'Local map files match the last successful world startup. Remote map revision unknown.')
        return _row(key, 'verified' if result['state'] == 'current' else 'attention' if result['state'] == 'attention' else 'found', result['detail'], target=result['action']['target'])
    if key == 'opcodes':
        result = checklist._assets(engine)
        if result['state'] == 'current':
            return _row(key, 'verified', result['detail'], watch_paths=result['watch_paths'])
        return _row(key, 'attention', result['detail'])
    if key == 'scripts':
        matched = _matched_files(engine, key) if engine.profile == 'custom' else None
        if matched:
            return matched
        values = checklist._custom_scripts(engine) if engine.profile == 'custom' else checklist._independent_content(engine)
        passed = all(row['state'] in ('current','not_applicable') for row in values)
        return _row(key, 'verified' if passed else 'attention', 'Scripts match their recorded source.' if passed else ' '.join(row['label']+': '+row['detail'] for row in values if row['state'] not in ('current','not_applicable')))
    if key == 'client_files':
        import client_connection
        current = checkpoint.active(engine)
        if current:
            checkpoint.validate_binding(engine, current)
            checkpoint.verify_files(engine, current, 'client/')
        client, executable, identity = client_connection.local(engine)
        client_connection.pe_info(client_connection.read(client_connection.lookup(client, executable), client_connection.MAX_EXE))
        return _row(key, 'verified', 'Imported executable is a complete x86 PE application in: '+str(client.relative_to(engine.work))+'. Data and DLL compatibility are checked separately.')
    if key == 'compatibility':
        result = checklist._compatibility(engine, args)
        if engine.profile != 'custom':
            from client_connection import status as connection_status
            engine._local_client()
            if engine.profile == 'takp':
                import takp_client
                client = engine._local_client()
                for name, digest in takp_client.PATCHES.items():
                    if dep.digest(takp_client.file_at(client, name, True), engine.check_cancel) != digest:
                        raise ValueError('Prepare the client to install the matched TAKP helper: '+name)
                return _row(key, 'verified', 'TAKP helpers match the bundled client dependencies. Confirm first login on device.')
            return _row(key, 'optional', 'Traditional client compatibility is confirmed at first login; local generated files are checked separately.', target='client-connection-reload')
        if result.get('installed_pair_verified'):
            # An unavailable or newer source checkout is an Updates concern.
            # Preflight has verified the DLL hash and deployed zone revision.
            return _row(key, 'verified', 'Installed client add-on matches the deployed server. Check for source changes in Updates.')
        return _row(key, 'verified' if result['state'] == 'current' else 'attention', result['detail'])
    if key == 'connection':
        from client_connection import status as connection_status
        value = connection_status(engine, {})
        host = value.get('host', {})
        if not host.get('exists') or host.get('warning') or not host.get('can_save'):
            return _row(key, 'attention', host.get('warning') or 'Review the local login address and port in this panel.')
        expected_port = engine.config.get('login_port',6000 if engine.profile=='takp' else 5999)
        if host.get('host') not in ('127.0.0.1','localhost','::1') or host.get('port') != expected_port:
            return _row(key,'attention','Client points to '+str(host.get('host'))+':'+str(host.get('port'))+'. Review it for this local server; the address was not changed.')
        return _row(key, 'verified', 'Client targets the local login endpoint. Live login is confirmed at launch.')
    _database_ready(engine, allow_start)
    if key == 'client_data':
        result = checklist._client_data(engine, {})
        if not result.get('local_export_matches'):
            return _row(key, 'attention', result['detail'])
        receipt = _read(engine, 'logs/client-data-sync.json', {})
        if receipt.get('database_fingerprint') != client_fingerprint(engine):
            return _row(key, 'attention', 'Refresh generated client data to match the current database. Existing runtime, world and account are retained.')
        return _row(key, 'verified', 'Exported files match the current database fingerprint and every required client location.')
    if key == 'database':
        required = {'account','character_data','rule_values','rule_sets','variables'}
        tables = set(engine.mysql('SHOW TABLES;').splitlines()[1:])
        if required - tables:
            raise ValueError('Database is missing required tables: '+', '.join(sorted(required-tables)))
        if engine.profile == 'custom':
            receipt = _matched(engine)
            if not receipt:
                return _row(key, 'found', 'Database tables are readable. Review migrations against the installed server before declaring them verified.')
            package = _read(engine, 'builds/matched-'+str(receipt.get('release_sha256',''))[:16]+'/release.json', {})
            expected = receipt.get('database_versions', package.get('database_versions'))
            actual = engine.mysql('SELECT version,bots_version,custom_version FROM db_version;').splitlines()[1:]
            if not expected or actual != ['\t'.join(map(str,expected))]:
                return _row(key, 'attention', 'Database versions do not match the installed matched-release evidence. Review the matched update; this check runs no migrations.')
            if receipt.get('checks'):
                import world_sql
                world_sql.audit_bots(engine)
                repairs = world_sql.verify_record(engine, receipt)
                return _row(key, 'verified', 'Schema and '+str(len(repairs))+' recorded repair checks match. See Update details for preserved rows.')
            return _row(key, 'verified', 'Database and bot migration versions match the installed release: '+', '.join(map(str,expected))+'.')
        if engine.profile == 'takp':
            versions = engine.mysql('SELECT version FROM takp_bot_schema ORDER BY version;').splitlines()[1:]
            if versions != list(map(str, range(1,12))):
                raise ValueError('TAKP bot migrations 001–011 are incomplete')
        return _row(key, 'verified', 'Required profile tables are readable'+(' and all 11 TAKP bot migrations are installed.' if engine.profile=='takp' else '. Server-specific migration checks remain enforced at startup.'))
    if key == 'account':
        table = 'tblLoginServerAccounts' if engine.profile=='takp' else 'account'
        values = engine.mysql('SELECT COUNT(*) FROM '+table+';').splitlines()[1:]
        if len(values)!=1 or not values[0].isdigit():
            raise ValueError('Cannot inspect local account availability')
        count = int(values[0])
        if count:
            return _row(key, 'verified', str(count)+' existing account(s) retained. No account was recreated.', target='takp-create-account' if engine.profile=='takp' else 'server')
        if engine.profile != 'takp':
            config = _read(engine, 'server/login.json', {})
            if config.get('account',{}).get('auto_create_accounts') is True:
                return _row(key, 'verified', 'Local login is configured to create your account at first login. Existing accounts are retained.', target='server')
        return _row(key, 'input', 'Create a local account in this step before first login.')
    if key == 'bots':
        import bots
        shape = bots._schema(engine)  # Read-only: do not call context(), which initializes identity tables.
        deployment = _read(engine, 'server/bin/build-info.json', {})
        if engine.profile == 'takp':
            import takp_build
            takp_build.record(engine, 'server/bin')
        else:
            context = dict(engine=engine, profile=engine.profile, shape=shape, deployment=deployment)
            bridge = bots._modern_bridge(context)
            bridge._deployed(engine, context)  # Exact helper ABI and installed zone hash; no game process.
            bridge._database_schema(context)
            storage = bots.storage_status(context)
            if storage.get('needed') or not storage.get('available'):
                return _row(key, 'attention', storage.get('reason') or 'Review and enable transactional companion storage here; existing companions are retained.')
        return _row(key, 'verified', 'Offline companion schema checked; existing roster retained. Create and summon in-game to confirm gameplay.', tables=len(shape['tables']))
    if key == 'rules':
        if engine.profile != 'custom':
            count = engine.mysql('SELECT COUNT(*) FROM rule_values;').splitlines()[1:]
            return _row(key, 'verified', 'Saved profile rules are readable and retained.', values=count)
        names = ['Custom:AbsolutePetLimit','Custom:StarvationDeath','Custom:NPCWeaponModelProcs','Custom:BazaarExileUnauthedClients']
        # Show the stored values, never replace them with UI defaults.
        result = engine.mysql("SELECT ruleset_id,rule_name,rule_value FROM rule_values WHERE rule_name IN ("+','.join("'"+n+"'" for n in names)+') ORDER BY ruleset_id,rule_name;')
        values = [line.split('\t') for line in result.splitlines()[1:]]
        if any(len(value)!=3 for value in values) or set(names)-{value[1] for value in values}:
            return _row(key,'found','Some preferred rules have no stored value. Review the active ruleset; no defaults were written.',values=values)
        return _row(key, 'verified', 'Saved gameplay rules inspected. Inspection has not changed any rule.', values=values)
    raise ValueError('Unknown setup check')


def scan(engine, args=None, automatic=False):
    args = args or {}
    if args.get('__profile', engine.profile) != engine.profile:
        raise ValueError('Profile changed. Reopen setup.')
    keys = args.get('checks', list(CHECKS))
    if not isinstance(keys, list) or not keys or set(keys)-ALL:
        raise ValueError('Invalid setup checks')
    if not isinstance(args.get('allow_database_start', False), bool):
        raise ValueError('Invalid database check option')
    if not automatic and args.get('allow_database_start') and engine.config.get('world_restore_binding'):
        import world_update
        world_update.revalidate_restore(engine)
    with LOCK:
        record = load(engine)
        _split_legacy_check(record)
        if 'opcodes' in keys and 'scripts' not in keys and record['rows'].get('scripts', {}).get('recheck_with_opcodes'):
            keys = [*keys, 'scripts']
        record['checking'] = True
        _save(engine, record)
    try:
        for key in keys:
            engine.check_cancel()
            with LOCK:
                record = load(engine)
                record['rows'][key] = _row(key, 'verifying', 'Checking the installed component…')
                _save(engine, record)
            if getattr(engine, 'current_job', None) is not None:
                engine.current_job['progress'] = {'message': 'Verifying '+CHECKS[key][1]}
            try:
                row = _check(engine, key, args.get('allow_database_start', False), args)
            except (ValueError, OSError, KeyError, TypeError, AttributeError, IndexError, subprocess.TimeoutExpired) as error:
                engine.check_cancel()
                row = _row(key, 'attention' if _detected(engine,key) else 'input', str(error))
            try:
                row['signature'] = _signature(engine, key, row.get('watch_paths'))
            except (OSError, ValueError) as error:
                engine.check_cancel()
                row = _row(key, 'attention', str(error))
            row['checked_at'] = time.time()
            with LOCK:
                record = load(engine)
                record['rows'][key] = row
                _event(record, row['label']+': '+('verified' if row['state']=='verified' else row['detail']), row['state'])
                _save(engine, record)
    finally:
        with LOCK:
            record = load(engine)
            record.update(checking=False, checked_at=time.time())
            _save(engine, record)
    return status(engine)


def _client_preview(engine, filename):
    """Inspect only the staged ZIP. No installation or world mutation here."""
    import client_identity
    from engine import MAX_EXTRACT_BYTES, MAX_FILES
    from pathlib import PurePosixPath
    if not isinstance(filename, str) or not filename or Path(filename).name != filename:
        raise ValueError('Choose the client ZIP again using the file picker')
    archive = dep.confined(engine, engine.work / 'incoming' / filename)
    if not archive.is_file():
        raise ValueError('The selected client ZIP is missing. Choose it again in Your files.')
    details = {}
    try:
        with zipfile.ZipFile(archive) as source:
            total = 0
            executables = []
            members = set()
            for index, item in enumerate(source.infolist(), 1):
                total += item.file_size
                if index > MAX_FILES or total > MAX_EXTRACT_BYTES:
                    raise ValueError('The client ZIP exceeds the supported import size')
                path = PurePosixPath(item.filename)
                if (path.is_absolute() or '..' in path.parts or '\\' in item.filename
                        or (path.parts and ':' in path.parts[0])
                        or stat.S_ISLNK(item.external_attr >> 16) or item.flag_bits & 1):
                    raise ValueError('Choose an unencrypted game ZIP containing only ordinary files and folders')
                if item.is_dir() or not item.file_size:
                    continue
                members.add(path)
                if path.name.casefold() == 'eqgame.exe':
                    executables.append(item)
            if client_identity.alternate(engine):
                program, assets = client_identity.archive_layout(members, client_identity.kind(engine))
                details['includes_assets'] = assets is not None
                if program:
                    entry = source.getinfo(str(program))
                    with source.open(entry) as stream:
                        identity = client_identity.binary_info(stream, entry.file_size, client_identity.kind(engine), engine.check_cancel)
                        details['program_format'] = identity['format']
            else:
                if len(executables) != 1:
                    raise ValueError('Choose a complete client ZIP with exactly one eqgame.exe')
                exe = executables[0]
                root = PurePosixPath(exe.filename).parent
                files = {path.name.casefold() for path in members if path.parent == root}
                if engine.profile == 'takp':
                    if not {'eqmac.exe', 'eqmain.dll', 'eqgfx_dx8.dll', 'eqstr_en.txt'} <= files:
                        raise ValueError('Choose the complete Windows TAKP 2.1 or 2.2 ZIP, including eqmac.exe')
                    if not files.intersection({'spells_en.txt', 'spells_us.txt'}):
                        raise ValueError('Choose a complete TAKP ZIP with spells_en.txt or the legacy spells_us.txt')
                    if not any(name.endswith('.s3d') for name in files):
                        raise ValueError('Choose a complete TAKP ZIP with .s3d zone and model files')
                elif 'eqmac.exe' in files and 'eqgfx_dx8.dll' in files:
                    raise ValueError('This is a TAKP client. Choose a Rain of Fear II client ZIP instead.')
                if not any(name.endswith(('.s3d', '.eqg')) for name in files):
                    raise ValueError('Choose a complete game ZIP including the zone and model files')
                # Use the final installation check before accepting the input.
                # A truncated MZ file would otherwise survive until after imports.
                import client_connection
                if exe.file_size > client_connection.MAX_EXE:
                    raise ValueError('The selected eqgame.exe exceeds the supported size')
                with source.open(exe) as stream:
                    try:
                        client_connection.pe_info(stream.read(client_connection.MAX_EXE + 1))
                    except ValueError as error:
                        raise ValueError('Choose a complete game ZIP with a valid 32-bit Windows eqgame.exe') from error
    except (zipfile.BadZipFile, NotImplementedError, EOFError) as error:
        raise ValueError('Choose a readable ZIP of your complete game directory') from error
    free = shutil.disk_usage(engine.work).free
    if free < total + 64 * 1024**2:
        raise ValueError('Insufficient free space to extract the client. Free storage and review again.')
    return {'client_bytes': total, 'free_bytes': free, **details}


def _input_stamps(engine, steps):
    """Require a new review if a private staged input was replaced."""
    result = {}
    for step in steps:
        args = step['args']
        if step['operation'] == 'import_client_zip':
            name = 'incoming/' + args['file']
        elif step['operation'] == 'import_database' and args.get('selection', '').startswith('incoming/'):
            name = args['selection'].split('!', 1)[0]
        else:
            continue
        path = dep.confined(engine, engine.work / name)
        if path.parent != engine.work / 'incoming' or not path.is_file():
            raise ValueError('A selected file is missing. Choose it again in Your files.')
        st = path.stat()
        result[name] = [st.st_size, st.st_mtime_ns, st.st_ctime_ns]
    return result


def _task_label(operation, values):
    if operation == 'setup_matched_install':
        return 'Install matched Custom release ' + values['version'] + ' and preserve gameplay rules and companions'
    if operation == 'import_content':
        return 'Download quests, plugins and Lua modules' if values['kind'] == 'quests' else 'Download server assets and opcodes'
    return {
        'import_client_zip': 'Import your game client',
        'import_database': 'Import the selected database into this new world',
        'import_source': 'Download server source',
        'import_maps': 'Download maps',
        'build': 'Compile the server on this device',
        'deploy': 'Deploy the staged server',
        'prepare_client': 'Prepare the client and refresh game data',
        'takp_setup': 'Prepare TAKP source, missing content and server assets',
        'takp_initialize_database': 'Initialize the included TAKP database'
    }[operation]


def preview(engine, args):
    """Prepare a concrete, bounded plan. Imports/overwrites require their own inputs."""
    import client_identity
    if engine.server_running():
        raise ValueError('Stop the server before preparing setup work. No session was stopped.')
    record = status(engine)
    rows = {r['id']:r for r in record['rows']}
    steps = []
    requests = args.get('tasks', [])
    allowed = {'import_content','import_source','import_maps','import_database','import_client_zip','build','deploy','prepare_client','takp_setup','takp_initialize_database','setup_matched_install'}
    if not isinstance(requests, list) or len(requests)>11:
        raise ValueError('Invalid setup task list')
    seen = set()
    for request in requests:
        if not isinstance(request,dict) or request.get('operation') not in allowed or request['operation'] in seen:
            raise ValueError('Invalid or repeated setup task')
        operation = request['operation']; values = request.get('args', {})
        client_identity.guard_operation(engine, operation)
        if not isinstance(values,dict) or values.get('replace') or values.get('__profile',engine.profile)!=engine.profile:
            raise ValueError('Replacement requires the component’s separate review')
        if operation == 'import_content':
            kind = values.get('kind')
            if engine.profile != 'traditional' or kind not in ('quests', 'assets') or ('content', kind) in seen:
                raise ValueError('Choose each Traditional quest or asset package only once')
            if not values.get('url') or values.get('file'):
                raise ValueError('Select an online Traditional content source or use the manual ZIP importer')
            seen.add(('content', kind))
            if (engine.work / 'server' / kind).exists():
                continue
        else:
            seen.add(operation)
        # Fresh setup never overwrites detected inputs, even if the UI is stale.
        present = {'import_source': (engine.work/'sources/current').exists(),
                   # Engine creates an empty maps directory for every new world.
                   # Keep any existing content for explicit manual review.
                   'import_maps': (engine.work/'maps').exists() and (
                       not (engine.work/'maps').is_dir() or any((engine.work/'maps').iterdir())),
                   'import_database': bool(engine.config.get('database_imported')),
                   'takp_initialize_database': bool(engine.config.get('database_imported')),
                   'import_client_zip': bool(engine._local_client(required=False)) or (engine.work/'client/current').exists(),
                   'build': (engine.work/'server/bin/world').exists(),
                   'deploy': (engine.work/'server/bin/world').exists()}
        if operation == 'takp_setup':
            import takp_runtime
            defaults = takp_runtime.setup_defaults(engine)
            present['takp_setup'] = (not defaults and (engine.work/'sources/current/trasc-source.json').is_file()
                                     and takp_runtime._component(engine,'assets')['imported'])
        if present.get(operation):
            continue
        if operation == 'build' and (engine.work/'server/bin.staged/build-info.json').is_file():
            continue
        if operation == 'setup_matched_install':
            import matched_release
            matched_release.require_eligible(engine)
            release = matched_release.pin()
            values = {'release_sha256':release['sha256'], 'version':release['version']}
        label = _task_label(operation, values)
        source = values.get('url') or values.get('selection') or values.get('file')
        if source:
            label += ' · ' + str(source)
        steps.append({'operation': operation, 'args': copy.deepcopy(values), 'label': label})
    if not client_identity.alternate(engine) and engine.config.get('database_imported') and engine._local_client(required=False) and (engine.work/'server/bin/export_client_files').is_file():
        if rows['client_data']['state'] != 'verified' and 'prepare_client' not in seen:
            steps.append({'operation':'export_client','args':{},'label':'Refresh generated client data from the current database'})
    token = args.get('matched_token')
    if token:
        import matched_release
        matched_release.require_eligible(engine)
        if not re.fullmatch('[0-9a-f]{32}',str(token)):
            raise ValueError('Review this profile’s matched update first')
        review = _read(engine, 'backups/matched-update/preview.json', {})
        pending = _read(engine, 'backups/matched-update/pending.json', {})
        if token not in (review.get('token'), pending.get('token')):
            raise ValueError('Matched review expired. Review the update again.')
        if requests:
            raise ValueError('Finish first-install inputs before applying a matched update')
        steps.insert(0, {'operation':'matched_release_apply','args':{'token':token,'confirmed':True},'label':'Install the reviewed matched release, migrate with saved rules retained, and verify companion support'})
        steps = [step for step in steps if step['operation'] != 'export_client']
    if args.get('resume') is True:
        previous=record.get('plan') or {}
        if previous.get('state') not in ('paused','interrupted'):
            raise ValueError('No paused setup plan is available; review the current installation')
        steps=copy.deepcopy(previous.get('steps',[])[previous.get('completed',0):])
        # Android can stop the process after an import is activated but
        # before the corresponding ledger write. A successful client import
        # removes its staged ZIP. Keep the installed copy and verify it.
        if engine._local_client(required=False):
            steps = [step for step in steps if step['operation'] != 'import_client_zip']
        if engine.config.get('database_imported'):
            steps = [step for step in steps if step['operation'] not in ('import_database', 'takp_initialize_database')]
    import template_inputs
    for step in steps:
        template_inputs.guard_setup(engine, step['operation'], step['args'])
    if not steps or steps[-1]['operation'] != 'setup_scan':
        steps.append({'operation':'setup_scan','args':{'allow_database_start':True},'label':'Verify the current installation and retain each result'})
    space = {}
    for step in steps:
        if step['operation'] == 'import_client_zip':
            space = _client_preview(engine, step['args'].get('file'))
        if step['operation'] == 'import_database' and args.get('guided'):
            selection = step['args'].get('selection')
            seed = next((c for c in engine.database_catalog() if c['id'] == selection), None)
            if not seed or seed['kind'] not in ('sql', 'peq_bundle'):
                raise ValueError('Choose a full database or a complete supported bundle in Your files.')
            if seed['kind'] == 'peq_bundle' and engine.profile != 'traditional':
                raise ValueError('A five-part PEQ archive belongs to Traditional. Choose the full Triptych SQL database.')
            if seed['kind'] == 'sql' and re.search(r'(?:^|[!/])(?:\d+-)?create_tables_(?:content|login|player|state|system)\.sql(?:\.gz)?$', selection, re.I):
                raise ValueError('Choose the complete five-part PEQ ZIP for Traditional or a full matching SQL database. A single PEQ component is incomplete.')
    if client_identity.kind(engine) == 'hailstone':
        installed = client_identity.summary(engine)
        has_windows = space.get('program_format', installed.get('format')) == 'pe'
        has_assets = installed['assets_present'] or space.get('includes_assets')
        if not has_windows or not has_assets:
            steps = [step for step in steps if step['operation'] != 'prepare_client']
    opcode_paths = rows['opcodes'].get('watch_paths') if rows['opcodes']['state'] == 'verified' else None
    plan = {'token':secrets.token_hex(16),'profile':engine.profile,'epoch':_epoch(engine),
            'space':space, 'input_stamps':_input_stamps(engine, steps),
            'created_at':time.time(),'state':'reviewed','steps':steps,'completed':0,
            'opcode_watch_paths':opcode_paths,
            'signature':{key:_signature(engine,key,opcode_paths) for key in CHECKS},
            'message':'Existing database, accounts and gameplay choices are retained. Only the listed tasks will run.'}
    with LOCK:
        saved = load(engine)
        saved['plan'] = plan
        _save(engine, saved)
    return plan


def _after_task(engine, plan, step, index):
    """Keep running work across the database identity change of a fresh seed.

    A restored or unrelated database must never inherit a prior plan or green
    checks. Only the same in-flight import can carry its progress into the new
    identity. Read the latest ledger so a pause requested during import survives.
    """
    record = load(engine)
    if record['epoch'] != plan['epoch']:
        previous = _read(engine, LEDGER, {})
        latest = previous.get('plan') or {}
        if not (step['operation'] == 'import_database'
                and 'setup_restore_epoch' not in engine.config
                and engine.config.get('database_imported')
                and engine.config.get('database_source') == step['args'].get('selection')
                and previous.get('profile') == engine.profile == plan['profile']
                and previous.get('epoch') == plan['epoch']
                and latest.get('token') == plan['token']
                and latest.get('state') == 'running'
                and latest.get('completed') == index):
            raise ValueError('The selected database changed. Verify this profile and review setup again.')
        record = _new(engine)
        plan['epoch'] = record['epoch']
        record['plan'] = dict(latest, epoch=record['epoch'])
        record['events'] = previous.get('events', [])[-39:]
    active = record.get('plan') or {}
    if active.get('token') != plan['token'] or active.get('state') != 'running':
        raise ValueError('Setup changed during this task. Verify this profile and review setup again.')
    return record


def run(engine, args):
    if args.get('confirmed') is not True:
        raise ValueError('Review the setup plan before continuing')
    with LOCK:
        record = load(engine)
        plan = record.get('plan')
        if not isinstance(plan,dict) or plan.get('token') != args.get('token') or plan.get('state') != 'reviewed' or plan.get('epoch') != _epoch(engine):
            raise ValueError('This setup plan expired or already ran. Review remaining work again.')
        try:
            if any(plan['signature'].get(key) != _signature(engine,key,plan.get('opcode_watch_paths')) for key in CHECKS):
                raise ValueError('Installation changed after review. Review remaining tasks again.')
            if plan.get('input_stamps', {}) != _input_stamps(engine, plan['steps']):
                raise ValueError('A selected file changed after review. Review setup again.')
        except (OSError, ValueError) as error:
            # A stale token must never be re-offered as an install button on
            # the next status refresh. Keep the pending tasks for re-review.
            plan.update(state='interrupted', error=str(error))
            _event(record, str(error), 'attention')
            _save(engine, record)
            raise
        plan['state']='running'
        _save(engine,record)
    try:
        for index, step in enumerate(plan['steps']):
            with LOCK:
                record=load(engine)
                if record['plan'].get('pause_requested'):
                    record['plan']['state']='paused'
                    _event(record,'Paused after the completed task. Review remaining work to resume.','paused')
                    _save(engine,record)
                    return dict(status(engine),message='Paused safely. Completed tasks are retained; review the remaining tasks to resume.')
            engine.check_cancel()
            if engine.server_running():
                raise ValueError('Server started while preparing setup. Stop it before resuming.')
            if engine.current_job is not None:
                engine.current_job['progress']={'message':step['label']}
            if step['operation'] == 'import_client_zip' and (engine.work / 'client/current').exists():
                raise ValueError('A client is already installed. Verify the profile or review replacement separately.')
            import template_inputs
            template_inputs.guard_setup(engine,step['operation'],step['args'])
            invalidate(engine, step['operation'], step['args'])
            if step['operation']=='setup_matched_install':
                import matched_release
                if matched_release.pin()['sha256'] != step['args']['release_sha256']:
                    raise ValueError('Matched package changed after review. Review the plan again.')
                reviewed=matched_release.preview(engine,{})
                if reviewed.get('conflicts'):
                    raise ValueError('Matched package has local file conflicts. Review the matched update in this step: '+', '.join(reviewed['conflicts'][:12]))
                result=matched_release.apply(engine,{'token':reviewed['token'],'confirmed':True})
            else:
                result = scan(engine, step['args']) if step['operation']=='setup_scan' else engine.dispatch(step['operation'],step['args'])
            with LOCK:
                record=_after_task(engine, plan, step, index)
                record['plan']['completed']=index+1
                _event(record,step['label']+' completed')
                _save(engine,record)
        with LOCK:
            record=load(engine)
            record['plan']['state']='complete' if status(engine)['ready'] else 'needs_attention'
            _save(engine,record)
        return dict(status(engine), message='Listed setup tasks completed and checked. Review any remaining needs on this page.')
    except Exception as error:
        with LOCK:
            record=load(engine)
            if (record.get('plan') or {}).get('token') == plan['token']:
                record['plan'].update(state='interrupted',error=str(error))
            _event(record,'Setup paused: '+str(error),'attention')
            _save(engine,record)
        raise


def pause(engine,args):
    with LOCK:
        record=load(engine)
        if (record.get('plan') or {}).get('state')!='running':
            raise ValueError('No setup plan is running')
        record['plan']['pause_requested']=True
        _save(engine,record)
    return {'message':'Pause requested. The current task will finish its safe checkpoint first.'}


def confirm_device(engine,args):
    scope=args.get('scope')
    if args.get('confirmed') is not True or scope not in ('world_entry','companion_summon'):
        raise ValueError('Explicitly confirm the device test you completed')
    with LOCK:
        record=load(engine)
        record.setdefault('device_checks',{})[scope]={'at':time.time(),'state':'user_confirmed'}
        _event(record,'User confirmed '+scope.replace('_',' '),'user_confirmed')
        _save(engine,record)
    return status(engine)
