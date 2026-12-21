"""Install an APK-pinned Custom release with durable recovery and rule retention."""
import gzip
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import time

import client_addons
import custom_deployment as dep
import gameplay_rules
import modern_bot_bridge

PENDING = 'backups/matched-update/pending.json'
BOT_BOOTSTRAP_SHA256 = '811e5bb0eb87954771b9d11cba313f03f0a15793f19a6f5be059557013a1c0e7'


def bootstrap_bots(engine, sql):
    """Initialize an absent bot schema from the qualified, offline seed only."""
    if dep.digest(sql) != BOT_BOOTSTRAP_SHA256:
        raise ValueError('The offline bot bootstrap does not match this release')
    tables = set(re.findall(r'CREATE TABLE `([a-z_]+)`', sql.read_text()))
    if len(tables) != 18 or any(not name.startswith('bot_') for name in tables):
        raise ValueError('Invalid offline bot bootstrap inventory')
    existing = set(engine.mysql('SHOW TABLES;').splitlines()[1:])
    if 'bot_data' in existing:
        return False  # Native migrations preserve an existing roster.
    version = engine.mysql('SELECT bots_version FROM db_version;').splitlines()
    if version[1:] != ['0'] or existing.intersection(tables):
        raise ValueError('Incomplete bot schema: restore a complete database before updating')
    engine.run(['mariadb', '--defaults-extra-file=' + str(engine.mysql_options),
                engine.config['database']], input_file=sql, private=True, timeout=240)
    return True


def prepare_runtime(engine):
    """Create the runtime layout also when no source build has been deployed."""
    runtime = engine.work/'server'
    cfg = json.loads((runtime/'eqemu_config.json').read_text())['server']['directories']
    for name in (cfg['shared_memory'], cfg['logs'], 'export'):
        path = Path(name)
        target = dep.confined(engine, path if path.is_absolute() else runtime/path)
        target.mkdir(parents=True, exist_ok=True)
    maps = runtime/'maps'
    if not maps.exists() and not maps.is_symlink():
        dep.confined(engine, maps)
        maps.symlink_to(engine.work/'maps', target_is_directory=True)


def pin():
    value = json.loads(Path(__file__).with_name('matched-release.json').read_text())
    if value.get('format') != 1 or not value.get('available'):
        raise ValueError('This launcher build has no qualified matched release')
    return value


TRIPTYCH_REPOSITORY = 'https://github.com/Russianranger/Triptych-Triumvirate'


def eligible(engine):
    """Only install the pinned binary, schema and client package on its matching template."""
    if engine.profile != 'custom' or getattr(engine, 'client_kind', 'rof2') != 'rof2':
        return False
    import template_inputs
    # The package includes its own binaries, seed and quests. A named
    # world's declared substitutes must go through its source build.
    if any(f['kind'] in ('database', 'dependency', 'quests') for f in template_inputs.declarations(engine)['files']):
        return False
    repo = engine.config.get('repo', TRIPTYCH_REPOSITORY).rstrip('/').removesuffix('.git').casefold()
    if repo != TRIPTYCH_REPOSITORY.casefold():
        return False
    if getattr(engine, 'instance', 'custom') == 'custom':
        return True
    marker = engine.work / 'sources/current/trasc-source.json'
    try:
        commit = pin()['source_commit']
        if not marker.exists():
            return not marker.parent.exists() and engine.config.get('ref') == commit
        source = json.loads(marker.read_text())
        return (source.get('type') == 'github' and source.get('repo', '').casefold() == repo
                and source.get('commit') == commit)
    except (OSError, ValueError, KeyError, TypeError):
        return False


def require_eligible(engine):
    if not eligible(engine):
        raise ValueError('The matched Triptych package requires its pinned Triptych source and RoF2 client. Build this world’s imported server source, then deploy the successful build.')


def require_complete(engine):
    if engine.profile == 'custom' and (engine.work / PENDING).exists():
        raise ValueError('Finish the interrupted matched update in Updates before starting the server')


def _ready(engine):
    dep.require_custom(engine)
    require_eligible(engine)
    dep.require_stopped(engine)
    if not engine.config.get('database_imported'):
        raise ValueError('Import your Custom database before applying this update')
    client = engine._local_client()
    dep.confined(engine, client)
    from client_spells import require_export_ready
    require_export_ready(engine.work, client)
    return client


def _hash(path):
    return dep.digest(path) if path.exists() else None


def _root(engine, release):
    return engine.work / 'builds' / ('matched-' + release['sha256'][:16])


def cache_package(engine, release):
    root = _root(engine, release)
    if not root.exists():
        archive = engine.work/'incoming'/release['file']
        dep.confined(engine, archive)
        if not archive.exists() or dep.digest(archive) != release['sha256']:
            engine.download(release['url'], archive)
        if dep.digest(archive) != release['sha256']:
            raise ValueError('Matched release download failed its pinned checksum')
        temporary = root.with_name(root.name + '.preparing-' + secrets.token_hex(4))
        from engine import extract_archive
        try:
            extract_archive(archive, temporary, limit=4*1024**3)
            os.replace(temporary, root)
        finally:
            if temporary.exists():
                shutil.rmtree(temporary)


def _verified(engine, release):
    root = _root(engine, release)
    dep.confined(engine, root)
    record = dep.read(engine, root / 'release.json')
    if record['source_commit'] != release['source_commit']:
        raise ValueError('Matched release source identity changed')
    inventory = dep.inventory(engine, root)
    actual = {name: info.get('sha256') for name, info in inventory.items() if name != 'release.json'}
    if actual != record['files'] or dep.digest(root/'release.json') != release['manifest_sha256']:
        raise ValueError('Matched release files changed; download the release again')
    if record['bot_creation_bridge'] != modern_bot_bridge.metadata('custom'):
        raise ValueError('This release does not match the launcher offline-bot adapter')
    return root, record


def _targets(engine, root):
    """Map package groups to the existing configured layout and Windows casing."""
    client = engine._local_client()
    layout = dep.destinations(engine)
    cfg = json.loads((engine.work/'server/eqemu_config.json').read_text())['server']
    directories = cfg.get('directories', {})
    result = {'bin': [engine.work/'server/bin'], 'client': [client],
              'quests': [Path(layout['quests'])], 'plugins': [Path(layout['plugins'])],
              'lua_modules': list(dict.fromkeys([*map(Path, layout['lua_module_paths']),
                                                Path(layout['quests'])/'lua_modules']))}
    for group in ('patches', 'opcodes'):
        path = Path(directories.get(group, '.'))
        result[group] = [path if path.is_absolute() else engine.work/'server'/path]
    return result


def _target(engine, directory, relative, group):
    target = client_addons.target_path(directory, relative) if group == 'client' else directory/dep.name(relative)
    if group in ('patches', 'opcodes'):
        try:
            parts = target.relative_to(engine.work/'server').parts
        except ValueError:
            raise ValueError('Opcode directories must remain inside the Custom server directory') from None
        if not parts or parts[0] in ('bin', 'bin.staged', 'bin.previous', 'shared', 'maps', 'export', 'logs'):
            raise ValueError('Opcode directory overlaps protected server files')
    return dep.confined(engine, target, group not in ('bin', 'client', 'patches', 'opcodes'))


def _plan(engine, release, root, record):
    targets = _targets(engine, root)
    previous = record.get('previous', {})
    installed_path = engine.work/'logs/matched-release.json'
    installed = dep.read(engine, installed_path).get('installed', {}) if installed_path.exists() else {}
    locks = set(client_addons.policy(engine)['locked'])
    rows = []
    for source_name in sorted(set(record['files']) | set(previous)):
        if '/' not in source_name:
            continue
        group, relative = source_name.split('/', 1)
        if group not in targets:
            continue
        if group == 'client' and Path(relative).name.casefold() in client_addons.PROTECTED:
            raise ValueError('Matched package contains protected client data: ' + relative)
        for directory in targets[group]:
            target = _target(engine, directory, relative, group)
            if target.exists() and not target.is_file():
                raise ValueError('Update target is not an ordinary file: ' + str(target))
            before, after = _hash(target), record['files'].get(source_name)
            if before == after:
                continue
            key = str(target.relative_to(engine.work))
            baseline = installed.get(key, previous.get(source_name))
            # Only remove an obsolete upstream file when its bytes are known.
            # Runtime-only local scripts are absent from both inventories.
            conflict = before is not None and baseline is not None and before != baseline
            if before is not None and baseline is None and group in ('quests', 'plugins', 'lua_modules'):
                conflict = True  # A newly added upstream name collides with a local script.
            if after is None and before != baseline:
                conflict = True
            if group == 'client' and relative.casefold() in locks:
                conflict = True
            rows.append({'target': key, 'source': source_name if after else None,
                         'before': before, 'after': after, 'conflict': conflict,
                         'mode': 0o755 if group == 'bin' and relative != 'build-info.json' else 0o644})
    return rows


def preview(engine, args):
    _ready(engine)
    release = pin()
    pending = engine.work/PENDING
    if pending.exists():
        saved = dep.read(engine, pending)
        if saved['release_sha256'] != release['sha256']:
            raise ValueError('Resume this pending update with its original launcher APK')
        return {'token': saved['token'], 'resume': True, 'phase': saved['phase'],
                'message': ('Restart the interrupted database migration from the verified pre-update backup.'
                            if saved.get('migration_started') and saved['phase'] == 'migrating' else
                            'Resume the interrupted matched update; its database and file backups are retained.')}
    cache_package(engine, release)
    root, record = _verified(engine, release)
    engine.write_config()
    rows = _plan(engine, release, root, record)
    value = {'format': 1, 'token': secrets.token_hex(16), 'release_sha256': release['sha256'],
             'database': engine.config['database'], 'rows': rows,
             'config_sha256': dep.destinations(engine)['config_sha256']}
    dep.atomic(engine, engine.work/'backups/matched-update/preview.json', value)
    conflicts = [r['target'] for r in rows if r['conflict']]
    return {'token': value['token'], 'resume': False, 'source_commit': record['source_commit'],
            'files': len(rows), 'deletions': sum(r['after'] is None for r in rows), 'conflicts': conflicts,
            'message': 'Ready to update server, scripts, opcodes and client files, migrate the existing database with saved rules retained, and export matching client data.'}


def _replace(source, target, mode):
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name('.' + target.name + '.matched-' + secrets.token_hex(4))
    try:
        shutil.copyfile(source, temporary)
        temporary.chmod(mode)
        with temporary.open('rb') as stream:
            os.fsync(stream.fileno())
        os.replace(temporary, target)
        dep._fsync(target.parent)
    finally:
        temporary.unlink(missing_ok=True)


def _install_files(engine, root, journal, path):
    history = engine.work/'backups/matched-update'/journal['token']
    dep.confined(engine, history)
    history.mkdir(parents=True, exist_ok=True)
    if journal['phase'] == 'prepared':
        for index, row in enumerate(journal['rows']):
            engine.check_cancel()
            target = dep.confined(engine, engine.work/dep.name(row['target']))
            if _hash(target) != row['before']:
                raise ValueError('A file changed after the update preview: ' + row['target'])
            if row['before'] is not None:
                row['old_mode'] = target.stat().st_mode & 0o777
                _replace(target, history/str(index), 0o400)
                if dep.digest(history/str(index)) != row['before']:
                    raise ValueError('Could not verify the pre-update file backup')
        journal['phase'] = 'installing'
        dep.atomic(engine, path, journal)
    for row in journal['rows']:
        engine.check_cancel()
        target = dep.confined(engine, engine.work/dep.name(row['target']))
        current = _hash(target)
        if current == row['after']:
            continue  # Resume after an interrupted replacement.
        if current != row['before']:
            raise ValueError('A file was edited during the pending update: ' + row['target'])
        if row['after'] is None:
            target.unlink()
            dep._fsync(target.parent)
        else:
            _replace(root/row['source'], target, row['mode'])
            if dep.digest(target) != row['after']:
                raise ValueError('Installed file failed checksum verification')
    journal['phase'] = 'migrating'
    dep.atomic(engine, path, journal)


def _restore_migration_backup(engine, journal):
    """Restart an interrupted SQL batch from its verified pre-update snapshot.

    A partially applied migration can satisfy its own existence check. Reusing
    that database would silently skip the remaining statements on retry.
    Services remain blocked by the pending journal throughout restoration.
    """
    backup = dep.confined(engine, engine.work/dep.name(journal['backup']['file']))
    if (not backup.is_relative_to(engine.work/'backups')
            or not journal.get('backup_sha256')
            or dep.digest(backup) != journal['backup_sha256']):
        raise ValueError('Cannot verify the original database backup; update remains stopped')
    database = journal['database']
    if not re.fullmatch(r'[A-Za-z0-9_]{1,64}', database) or database != engine.config['database']:
        raise ValueError('The migration backup belongs to another database')
    restored = dep.confined(engine, engine.work/'run/matched-database-restore.sql')
    try:
        with gzip.open(backup, 'rb') as source, restored.open('wb') as output:
            for line in source:
                engine.check_cancel()
                upper = line.lstrip().upper()
                if not upper.startswith((b'CREATE DATABASE ', b'USE `', b'USE ')):
                    output.write(line)
        if dep.digest(backup) != journal['backup_sha256']:
            raise ValueError('Database backup changed while preparing recovery')
        engine.check_cancel()
        engine.mysql(f'DROP DATABASE IF EXISTS `{database}`; CREATE DATABASE `{database}` CHARACTER SET utf8mb4;', database=False)
        engine.run(['mariadb', '--defaults-extra-file=' + str(engine.mysql_options), database],
                   input_file=restored, private=True)
    finally:
        restored.unlink(missing_ok=True)


def apply(engine, args):
    _ready(engine)
    release = pin()
    root, record = _verified(engine, release)
    path = engine.work/PENDING
    with dep.lease(engine):
        if path.exists():
            journal = dep.read(engine, path)
        else:
            journal = dep.read(engine, engine.work/'backups/matched-update/preview.json')
            if journal['token'] != args.get('token') or args.get('confirmed') is not True:
                raise ValueError('Review the matched update before installing')
            if journal['config_sha256'] != dep.destinations(engine)['config_sha256']:
                raise ValueError('Server directories changed; preview the update again')
            if any(row['conflict'] for row in journal['rows']):
                raise ValueError('Preserve or reconcile the listed local edits before applying this matched release')
            if journal['rows'] != _plan(engine, release, root, record):
                raise ValueError('Installed files changed; preview the update again')
            needed = sum((engine.work/r['target']).stat().st_size for r in journal['rows'] if r['before'])
            needed += sum((root/r['source']).stat().st_size for r in journal['rows'] if r['source'])
            if shutil.disk_usage(engine.work).free < needed + 512*1024**2:
                raise ValueError('Not enough space for matched files and their rollback copies')
            engine.ensure_db()
            journal.update(phase='prepared', backup=engine.backup_database({}), started=time.time())
            backup = dep.confined(engine, engine.work/dep.name(journal['backup']['file']))
            journal['backup_sha256'] = dep.digest(backup)
            with backup.open('rb') as stream:
                os.fsync(stream.fileno())
            dep._fsync(backup.parent)
            dep.atomic(engine, path, journal)
        if journal['release_sha256'] != release['sha256'] or journal['database'] != engine.config['database']:
            raise ValueError('The pending update does not match this release and database')
        if journal['token'] != args.get('token'):
            raise ValueError('Refresh the pending update before resuming')
        if journal['config_sha256'] != dep.destinations(engine)['config_sha256']:
            raise ValueError('Server configuration changed during the pending update; restore it before resuming')
        if journal['phase'] in ('prepared', 'installing'):
            _install_files(engine, root, journal, path)
        installed = _verify_installed(engine, root, record)
        # Never silently return old binaries to a potentially migrated database.
        # An error after this point keeps the journal and blocks ordinary start.
        engine.ensure_db()
        engine.write_config()
        prepare_runtime(engine)
        if journal['phase'] == 'migrating':
            if journal.get('migration_started'):
                _restore_migration_backup(engine, journal)
            journal['migration_started'] = True
            dep.atomic(engine, path, journal)
            journal['bot_schema_initialized'] = bootstrap_bots(engine, root/'bootstrap/bot_tables_bootstrap.sql')
            journal['rules'] = gameplay_rules.migrate(engine, include_bots=True)
            actual = engine.mysql('SELECT version,bots_version,custom_version FROM db_version;')
            versions = [int(v) for v in actual.splitlines()[1].split('\t')]
            if versions != record['database_versions']:
                raise ValueError('Database did not reach the matched server versions; update remains pending')
            journal['phase'] = 'exporting'
            dep.atomic(engine, path, journal)
        exported = engine.export_client({})
        if not exported.get('local_client_synced'):
            raise ValueError('Matching client data was not installed; update remains pending')
        engine.run([engine.work/'server/bin/shared_memory'], cwd=engine.work/'server', timeout=600)
        installed = _verify_installed(engine, root, record)
        dll_receipt = dep.read(engine, root/'verification/client-build.json')
        if (dll_receipt.get('sha256') != record['files'].get('client/dinput8.dll')
                or dll_receipt.get('source_identity', {}).get('commit') != record['source_commit']):
            raise ValueError('Client DLL provenance does not match this server release')
        manifest_path = engine.work/'logs/matched-client-source-manifest.json'
        _replace(root/'verification/client-source-manifest.json', manifest_path, 0o600)
        dll_receipt.update(file='client/current/dinput8.dll',
                           source_manifest=str(manifest_path.relative_to(engine.work)),
                           matched_release_sha256=release['sha256'])
        dep.atomic(engine, engine.work/'logs/client-dll-deploy.json', dll_receipt)
        receipt = {'format': 1, 'source_commit': record['source_commit'], 'release_sha256': release['sha256'],
                   'database_versions': record['database_versions'],
                   'installed': installed, 'finished': time.time(), 'backup': journal['backup'],
                   'file_backup': str(path.parent/journal['token']), 'rules': journal.get('rules'),
                   'export': exported}
        dep.atomic(engine, engine.work/'logs/matched-release.json', receipt)
        dep.atomic(engine, path.parent/journal['token']/'completed.json', receipt)
        path.unlink()
        dep._fsync(path.parent)
        return {'message': 'Matched update installed. Saved gameplay rules, characters and bots retained. Start the Custom server when ready.',
                'source_commit': record['source_commit'], 'database_backup': journal['backup']}


def _verify_installed(engine, root, record):
    installed = {}
    for group, directories in _targets(engine, root).items():
        for source, expected in record['files'].items():
            if source.startswith(group + '/'):
                for directory in directories:
                    target = _target(engine, directory, source.split('/', 1)[1], group)
                    if _hash(target) != expected:
                        raise ValueError('Matched update verification failed: ' + str(target))
                    installed[str(target.relative_to(engine.work))] = expected
    return installed
