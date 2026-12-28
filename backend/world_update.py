"""One worker job owns preflight, activation, verification and recovery."""
import json
import os
import re
import shutil
from pathlib import Path
import tempfile
import time
import bots
import client_addons
import client_spells
import content_baseline
import ferry_service
import gameplay_rules
import modern_bot_bridge
import inventory_bridge
import setup_workflow
import source_updates as su
import update_checklist
import world_checkpoint as cp
import world_sql
import world_target as target
import independent_update as independent


def status(engine):
    if independent.supported(engine):
        return independent.status(engine)
    if not target.supported(engine):
        return None
    try:
        previous = cp.read(engine.work, cp.PREVIOUS, {})
        report = cp.read(engine.work, cp.REPORT, {})
        if not report.get('sql'):
            prior = cp.read(engine.work, cp.LAST, {})
            if prior:
                report = dict(prior, **report, evidence_time=prior.get('time'))
        installed = cp.active(engine) or {}
        return {'target': target.COMMIT, 'installed': installed.get('source_commit'), 'previous': previous.get('id'), 'created': previous.get('created'),
                'pending': cp.confined(engine.work, cp.PENDING).exists(), 'report': report}
    except (ValueError, OSError) as error:
        return {'pending': True, 'message': str(error)}


def progress(engine, phase, message):
    engine.log('Update World · ' + message)
    if engine.current_job is not None:
        engine.current_job['progress'] = dict(phase=phase, message=message)
    cp.write(engine.work, cp.REPORT, dict(status='working', phase=phase, message=message,
                                          target=independent.revision(engine) if independent.supported(engine) else target.COMMIT, time=time.time()))
    engine.check_cancel()


def revalidate_restore(engine):
    """Bind an intact, restored Custom deployment to its fresh database epoch.

    Android rotates the epoch even for verified full archives to invalidate
    outstanding bot actions. Raw imports and player restores have no matching
    request. Recheck the saved revision offline before publishing any change.
    """
    cfg = engine.config
    request = cfg.get('world_restore_binding')
    if not isinstance(request, dict) or not target.supported(engine):
        return
    record = cp.active(engine)
    epoch = cfg.get('bot_database_epoch')
    if not record or record.get('database_epoch') == epoch:
        return
    active_path = cp.confined(engine.work, cp.ACTIVE)
    def matches():
        return (not cp.confined(engine.work, cp.PENDING).exists()
                and su._digest(active_path, engine.check_cancel) == request.get('sha256')
                and cp.active(engine) == record)
    if (not re.fullmatch('[a-f0-9]{32}', str(epoch))
            or not re.fullmatch('[a-f0-9]{32}', str(request.get('previous')))
            or request.get('previous') != record.get('database_epoch')
            or request.get('current') != epoch or not request.get('restore')
            or request['restore'] != cfg.get('setup_restore_epoch')
            or not cfg.get('database_imported')
            or not cp.confined(engine.work, 'database/mysql').is_dir() or not matches()):
        raise ValueError('Restored world does not match the archived deployment. Run Update World.')
    engine.log('Verifying restored world files and local database before Play')
    restored = dict(record, database_epoch=epoch)
    cp.validate_binding(engine, restored)
    target.validate_settings(engine)
    cp.verify_files(engine, restored)
    if not inventory_bridge.deployed(engine):
        raise ValueError('Restored server has lost its inventory Move adapter')
    modern_bot_bridge._deployed(engine, dict(profile='custom', deployment=cp.read(engine.work, 'server/bin/build-info.json')))
    engine.ensure_db(existing_only=True)
    check_database(engine, restored)
    engine.check_cancel()
    if not matches() or cfg.get('bot_database_epoch') != epoch:
        raise ValueError('Deployment changed while checking the restored world')
    cp.write(engine.work, cp.ACTIVE, restored)
    # If interrupted here, the new epoch already matches and cannot be reused
    # to endorse a different database or a different record.
    cfg.pop('world_restore_binding', None)
    engine.save()


def guard_start(engine):
    if cp.confined(engine.work, cp.PENDING).exists():
        raise ValueError('Restart the runtime to finish recovery before playing')
    revalidate_restore(engine)
    active = cp.active(engine)
    if active:
        cp.validate_binding(engine, active)
        if not inventory_bridge.deployed(engine):
            raise ValueError('Active server has lost its inventory Move adapter')
        cp.verify_files(engine, active, 'server/bin/')
        cp.verify_files(engine, active, 'client/')


def check_database(engine, record):
    world_sql.audit_bots(engine)
    world_sql.verify_record(engine, record)


def _reload(engine):
    engine.config = cp.read(engine.work, 'settings.json')
    engine.ensure_mysql_options()
    engine._client_dll_input_cache = {}
    engine._client_compatibility_zone_cache = None


def _transaction(engine, task, action):
    work = engine.work
    progress(engine, 'backup', 'Saving and checking the complete previous world')
    try:
        point = cp.create(engine, preserve_progress=action == "restore")
        engine.check_cancel()
    except Exception as error:
        cp.write(work, cp.REPORT, dict(status='stopped', time=time.time(), message=str(error)[:500]))
        raise
    cp.begin(work, point, action)
    try:
        report = task(point)
        engine.check_cancel()
        cp.write(work, cp.PREVIOUS, point)
        report.update(time=time.time(), checkpoint=point['id'])
        if action == 'update':
            cp.write(work, cp.LAST, report)
        cp.write(work, cp.REPORT, report)
        cp.finish(work)
        return report
    except Exception as error:
        # Cancellation must not interrupt restoration. A power loss leaves
        # pending.json for boot recovery before settings or MariaDB are read.
        engine.log('Restoring checkpoint after ' + str(error))
        try:
            cp.quiesce(engine)
            cp.replace(work, point)
            _reload(engine)
        except Exception as recovery_error:
            cp.write(work, cp.REPORT, dict(status='pending', time=time.time(), checkpoint=point['id'],
                     message='Recovery pending. Keep this world stopped. ' + str(recovery_error)[:350]))
            raise
        cp.write(work, cp.REPORT, dict(status='rolled_back', time=time.time(), checkpoint=point['id'],
                 message='Previous world restored and verified. ' + str(error)[:500]))
        cp.finish(work)
        raise ValueError('Previous world restored and verified. ' + str(error)) from error


def restore(engine, args):
    if not (target.supported(engine) or independent.supported(engine)):
        raise ValueError('Select the matching built-in world before restoring')
    if args.get('__profile',engine.profile) != engine.profile:
        raise ValueError('Profile changed. Reopen Updates.')
    if cp.confined(engine.work, cp.PENDING).exists():
        raise ValueError('Recovery is already pending')
    previous = cp.read(engine.work, cp.PREVIOUS)
    if not previous or args.get('checkpoint') != previous['id'] or args.get('confirmed') is not True:
        raise ValueError('Confirm the selected recovery point again')
    cp.require_profile(previous, engine.profile)
    cp.verify(engine.work, previous, engine.check_cancel,
              cp.transfer_progress(engine, 'restore', 'Checking selected recovery point'))
    cp.space(engine.work, max(cp.size(cp.location(engine.work, previous), engine.check_cancel),
                              cp.size(engine.work, engine.check_cancel)))

    def activate(point):
        progress(engine, 'restore', 'Restoring the database, files and settings together')
        cp.replace(engine.work, previous)
        _reload(engine)
        engine.ensure_db(existing_only=True)
        if independent.supported(engine):
            independent.validate_restored(engine)
        elif not world_sql.rows(engine, 'SELECT version FROM db_version;'):
            raise ValueError('Restored database did not pass its readiness check')
        cp.quiesce(engine)
        active = cp.active(engine)
        if active:
            cp.validate_binding(engine, active)
            cp.verify_files(engine, active)
        elif independent.supported(engine):
            active = independent._record(engine) or None
        return {'status': 'restored', 'message': 'Previous world restored. Your newer progress is saved separately.',
                'restored': previous['id'], 'active': active and active.get('source_commit')}
    return _transaction(engine, activate, 'restore')


def _players(engine, *, new_bot_schema=False):
    # A digest of stable keys, not gameplay counters, distinguishes even
    # equal-sized rosters. No player identifiers enter the public report.
    return {table: su.identity([] if new_bot_schema and table == 'bot_data' else
                               world_sql.rows(engine, f'SELECT {cols} FROM {table} ORDER BY 1;'))
            for table, cols in (('character_data', 'id,account_id,HEX(name)'),
                                ('bot_data', 'bot_id,owner_id,HEX(name)'), ('account', 'id'))}


def migrate(engine, server):
    world_sql.protect_groups(engine)
    before = world_sql.probe(engine, server)
    log = engine.work/'logs/world-migration.log'
    log.write_bytes(b'')
    old = getattr(engine, 'command_log', 'operation.log')
    try:
        engine.command_log = log.name
        gameplay_rules.migrate(engine, include_bots=True)
    finally:
        engine.command_log = old
    output = log.read_text(errors='replace')
    results = world_sql.verify(engine, server, before, output)
    evidence = world_sql.migration_summary(results, output)
    bot_checks = world_sql.audit_bots(engine, repair=True)
    return results, bot_checks, evidence


def _check_preserved(engine, roster, rules, stage):
    """Strict comparisons without including names, player IDs or saved values in the report."""
    actual = _players(engine)
    changes = [label for table, label in (('character_data', 'character roster'),
                                          ('account', 'accounts'), ('bot_data', 'bot roster'))
               if actual[table] != roster[table]]
    changed = set(map(tuple, rules)).difference(map(tuple, gameplay_rules._rows(engine)))
    if changed:
        bot = any(name.upper() == b'Bots:Enabled'.hex().upper() for _, name, _ in changed)
        changes.append(f'{len(changed)} saved rule(s)' + (' including Bots:Enabled' if bot else ''))
    if changes:
        raise ValueError('Preservation check failed after ' + stage + ' for ' + ', '.join(changes))


def launch_migrated(engine):
    """The guarded native CLI has already migrated this world and restored its rules.

    Suppress only the second boot pass. Earlier Triptych versions would
    also persist Bots:Enabled=true whenever bot_data existed.
    The world process loads the config before opening its TCP endpoint.
    """
    path = cp.confined(engine.work, 'server/eqemu_config.json')
    if not path.exists():
        path = cp.confined(engine.work, 'eqemu_config.json')
    original = path.read_bytes()
    config = json.loads(original)
    config['server']['auto_database_updates'] = False
    temporary = json.dumps(config, indent=2).encode()

    def save(data):
        # The server configuration contains local credentials.
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
            tmp = Path(out.name)
            try:
                out.write(data)
                out.flush()
                os.fsync(out.fileno())
                os.replace(tmp, path)
            finally:
                tmp.unlink(missing_ok=True)

    save(temporary)
    try:
        return engine._launch_custom()
    finally:
        try:
            if path.is_symlink() or path.read_bytes() != temporary:
                raise ValueError('Server configuration changed during startup')
            save(original)
        except Exception:
            if engine.server_running():
                engine.stop({})
            raise


def smoke(engine):
    ferry_service.boot(engine)
    engine.mysql("INSERT INTO launcher (name,dynamics) VALUES ('trasc',%d) ON DUPLICATE KEY UPDATE dynamics=VALUES(dynamics);" % int(engine.config['workers']))
    launch_migrated(engine)
    try:
        for _ in range(120):
            engine.check_cancel()
            if any(p.poll() is not None for p in engine.processes.values()):
                raise ValueError('Server stopped during local startup test')
            log = (engine.work/'logs/world.log').read_text(errors='replace')
            if 'Fork data fix [' in log and any('failed' in line.lower() for line in log.splitlines() if 'Fork data fix [' in line):
                raise ValueError('Fork repair failed during world startup')
            if 'Zone started with name [dynamic_' in log:
                return
            time.sleep(1)
        raise ValueError('No live dynamic zone registered during the startup test')
    finally:
        if not engine.stop({})['clean_shutdown']:
            raise ValueError('Startup test did not stop cleanly')


def _check_exports(engine):
    client = engine._local_client()
    client_spells.require_export_ready(engine.work, client)
    from engine import CLIENT_FILES
    locked = set(client_addons.policy(engine)['locked'])
    if any(p.casefold() in locked for n in CLIENT_FILES for p in (n, 'Resources/'+n)):
        raise ValueError('A generated data file is locked. Changes were stopped.')
    # User-owned data without a baseline cannot be assumed to be disposable.
    if not update_checklist._client_data(engine, {}).get('local_export_matches'):
        raise ValueError('Preserving local changes to generated client data. Review in Troubleshooting.')


def _verify_live(engine, record):
    cp.validate_binding(engine, record)
    cp.verify_files(engine, record)
    if not inventory_bridge.deployed(engine):
        raise ValueError('Second-screen Move failed installed zone verification')
    capability = modern_bot_bridge.capabilities(engine, dict(profile='custom', shape=bots._schema(engine),
        deployment=cp.read(engine.work, 'server/bin/build-info.json')))
    if not capability.get('offline_create'):
        raise ValueError('Offline bot creation failed verification: ' + capability.get('reason', ''))
    for key in ('compatibility', 'client_data'):
        row = setup_workflow._check(engine, key, True, {})
        if row['state'] != 'verified':
            raise ValueError(row['detail'])


def _activate(engine, candidate, folder, build_kind, plan, actions, dll, point, *, initial=False):
    work = engine.work
    progress(engine, 'install', 'Installing server, scripts, opcodes and NMS files')
    target.validate_settings(engine)
    engine.ensure_db(existing_only=True)
    # A pristine release has no bot_data to query until World creates it.
    # Both post-migration checks still read the real roster unconditionally.
    new_bot_schema = world_sql.needs_bot_setup(engine)
    roster = _players(engine, new_bot_schema=new_bot_schema)
    rules = gameplay_rules._rows(engine)
    target.install(engine, candidate, folder, actions, dll)
    if dll == 'install package':
        dll = 'compatible package'
    progress(engine, 'database', 'Applying database updates and verifying each repair')
    repairs, bot_checks, evidence = migrate(engine, engine.source_root()/'Release-NMS-Server')
    _check_preserved(engine, roster, rules, 'migration')
    if new_bot_schema:
        bot_checks['setup'] = 'created offline and verified'
    merchants = world_sql.ensure_merchant_cache(engine)
    progress(engine, 'client', 'Regenerating client data and checking the DLL')
    exported = engine.prepare_client({}) if initial else engine.export_client({})
    if exported.get('copied_files') != 8 or not exported.get('local_client_synced'):
        raise ValueError('Incomplete generated client data export')
    for f in (work/'server/bin').iterdir():
        if f.is_file():
            plan['installed']['server/bin/'+f.name] = su._digest(f)
    for path in (work/'server/.trasc-repairs').rglob('*.sql'):
        plan['installed'][path.relative_to(work).as_posix()] = su._digest(path)
    dll_path = client_addons.target_path(engine._local_client(), 'dinput8.dll')
    dll_sha = su._digest(dll_path)
    if dll_sha != cp.read(work, 'logs/client-dll-deploy.json')['sha256']:
        raise ValueError('Client DLL verification failed')
    plan['installed'][dll_path.relative_to(work).as_posix()] = dll_sha
    # Lock the verified export hashes from both destinations into the same record.
    for dest, source in engine._client_data_changes(engine._local_client()).items():
        expected = exported['sha256'][source.name]
        if su._digest(dest, engine.check_cancel) != expected:
            raise ValueError('Generated file differs from export: ' + dest.name)
        plan['installed'][dest.relative_to(work).as_posix()] = expected
    record = dict(plan, format=1, profile='custom', source_commit=target.COMMIT,
                  database=engine.config['database'], database_epoch=engine.config.get('bot_database_epoch'),
                  database_versions=world_sql.VERSIONS, checks=repairs, bot_checks=bot_checks, migration=evidence,
                  merchant_cache=merchants,
                  dll=dll, dll_sha256=dll_sha, export=exported.get('database_fingerprint'),
                  checkpoint=point['id'], created=time.time())
    cp.write(work, cp.ACTIVE, record)
    _verify_live(engine, record)
    progress(engine, 'startup', 'Testing local world startup and zone registration')
    smoke(engine)
    _check_preserved(engine, roster, rules, 'zone startup')
    _verify_live(engine, record)
    check_database(engine, record)
    progress(engine, 'verify', 'Checking the installed world against the active revision')
    if not (work/'maps'/content_baseline.MAPS_MARKER).exists():
        record['local_maps'] = su.identity(content_baseline.inventory(engine, work/'maps'))
        cp.write(work, cp.ACTIVE, record)
    setup_workflow.scan(engine, {'allow_database_start': True})
    checked = setup_workflow.load(engine)['rows']
    for key, row in checked.items():
        if key == 'rules' and row['state'] == 'found':
            continue  # Saved rows are identical. Missing optional rules remain absent.
        if row['state'] not in ('verified', 'optional'):
            raise ValueError('Startup verification failed for ' + key + ': ' + row['detail'])
    progress(engine, 'commit', 'Saving verified files and closing the database')
    cp.quiesce(engine)
    cp.flush_installed(engine, record, [dest for src, dest, _ in actions if src is None])
    exceptions = [name for name, r in repairs.items() if not r['verified']]
    review = exceptions or 'local layout retained' in evidence['schema'].values() or plan['preserved'] or bot_checks.get('preserved_legacy_objects')
    return dict(status='review' if review else 'verified',
                message='World started and verified.' + (' See details for preserved differences.' if review else ''),
                active=target.COMMIT, build=build_kind, merchant_cache=merchants,
                preservation='Accounts, character and bot rosters and saved rule values verified',
                features={'bots': 'utility verified', 'move': 'zone adapter verified'}, migration=evidence, sql=repairs, bots=bot_checks, nms=plan['nms'],
                counts=plan['counts'], removed=plan['removed'], preserved=plan['preserved'][:100],
                preserved_count=len(plan['preserved']), dll=dll, exported=8, startup='zone registered')


def _retire(work, folder):
    # The Android storage manager can finish an interrupted tree deletion.
    retired = folder.with_name('.removing-' + folder.name)
    if retired.exists() or retired.is_symlink() or not folder.is_dir() or folder.is_symlink():
        raise ValueError('Review retained folders in World storage')
    if cp.confined(work, cp.PENDING).exists():
        raise ValueError('World recovery pending')
    folder.rename(retired)
    su._fsync_parent(retired.parent)
    shutil.rmtree(retired)
    su._fsync_parent(retired.parent)


def _cleanup_committed(engine, report, new_build):
    # Called after the rollback journal is closed. An optional cleanup failure
    # must never roll back a healthy installation or start a second update.
    work = engine.work
    revision = independent.revision(engine) if independent.supported(engine) else target.COMMIT
    if (report.get('status') != 'verified' or report.get('active') != revision
            or not cp.confined(work, cp.ROOT+'/retain-latest').is_file()
            or cp.confined(work, cp.PENDING).exists()):
        return
    point = cp.read(work, cp.PREVIOUS)
    if (not point or point.get('id') != report.get('checkpoint') or
            cp.read(work, cp.LAST) != report or cp.read(work, cp.REPORT) != report or
            cp.read(work, cp.ACTIVE, {}).get('checkpoint') != point['id']):
        return
    saved = cp.location(work, point)
    if not saved.is_dir() or cp.read(work, cp.ROOT+'/'+point['id']+'/manifest.json') != point:
        return
    # Only remove the workspace made from scratch by this very job.
    # A retained retry, local source tree or independent compiler cache is not ours.
    if new_build and engine.profile == 'custom':
        bundle = cp.confined(work, target.BUNDLE)
        source = cp.read(bundle, 'sources/current/trasc-source.json', {})
        if source.get('commit') == target.COMMIT and bundle.parent == work/'builds':
            _retire(work, bundle)
            engine.log('World storage · removed verified temporary build')
    old = cp.read(saved, cp.PREVIOUS)
    if (not old or old.get('preserve_progress') or old.get('id') == point['id']
            or old.get('id') != cp.read(saved, cp.LAST, {}).get('checkpoint')):
        return
    # Protect the previous installation if anything about the saved copy
    # changed. The new recovery point was already read back before activation.
    cp.require_profile(old, engine.profile)
    expired = cp.verify(work, old, engine.check_cancel).parent
    if set(p.name for p in expired.iterdir()) != {'manifest.json', 'world'}:
        return
    if cp.read(work, cp.PREVIOUS) == point:
        _retire(work, expired)
        engine.log('World storage · removed superseded restore point')


def update(engine, args):
    if independent.supported(engine):
        return independent.update(engine, args)
    work = engine.work
    try:
        if cp.confined(work, cp.PENDING).exists():
            raise ValueError('Recovery is pending. Restart the runtime before updating.')
        target.check_origin(engine)
        progress(engine, 'preflight', 'Checking available space and the installed revision')
        if args.get('native_dinput8') is False:
            raise ValueError('Enable the native client DLL for this world before updating')
        record = cp.active(engine)
        if record and record['source_commit'] == target.COMMIT:
            # A profile imported via Android receives a new database epoch.
            # Never transfer its old verdict to the new incarnation. Run the
            # normal protected pipeline with a new checkpoint and reuse any
            # still-valid staged inputs. Play remains strict until it passes.
            try:
                cp.validate_binding(engine, record)
                cp.verify_files(engine, record)
            except (ValueError, FileNotFoundError):
                engine.check_cancel()
                engine.log('Previous deployment evidence changed. Rechecking all inputs.')
            else:
                if engine.server_running():
                    cp.quiesce(engine)
                engine.ensure_db(existing_only=True)
                _verify_live(engine, record)
                check_database(engine, record)
                review = bool(record.get('preserved') or record['bot_checks'].get('preserved_legacy_objects')
                              or 'local layout retained' in record.get('migration', {}).get('schema', {}).values()
                              or any(not v['verified'] for v in record['checks'].values()))
                result = dict(cp.read(work, cp.LAST, {}), status='review' if review else 'current',
                              time=time.time(), active=target.COMMIT, sql=record['checks'],
                              nms=record['nms'], counts=record['counts'], dll=record['dll'],
                              message=('Up to date with preserved differences. See Update details.' if review
                                       else 'Already up to date. No download or rebuild needed.'))
                cp.write(work, cp.REPORT, result)
                return result
        _check_exports(engine)
        cp.space(work, 4 * target.GIB + cp.size(work, engine.check_cancel))
        progress(engine, 'source', 'Preparing the compatible Triptych revision and checking Android features')
        new_build = not cp.confined(work, target.BUNDLE).exists()
        candidate = target.stage_source(engine)
        plan, actions = target.plan_files(engine, candidate)
        dll = target.plan_dll(engine, candidate)
        progress(engine, 'build', 'Checking existing binaries and compiling only if needed')
        if engine.server_running():
            progress(engine, 'shutdown', 'Saving zones and stopping local services')
            cp.quiesce(engine)
        folder, kind = target.build(engine, candidate)
        engine.log('Update World · Server binaries ' + kind + ' for ' + target.COMMIT[:12])
        # Reserve a complete checkpoint plus staged sources, incremental files and database overhead.
        incoming = sum(x['bytes'] for x in candidate._world_entries.values())
        incoming += sum(src.stat().st_size for src, _, _ in actions if src is not None)
        cp.space(work, cp.size(work, engine.check_cancel) + incoming + target.GIB)
        result = _transaction(engine, lambda point: _activate(engine, candidate, folder, kind, plan, actions, dll, point), 'update')
        try:
            _cleanup_committed(engine, result, new_build)
        except Exception as error:
            engine.log('World updated. Review remaining storage in Backups & files. ' + str(error)[:200])
        return result
    except Exception as error:
        report = cp.read(work, cp.REPORT, {})
        if report.get('status') != 'rolled_back' and not (work/cp.PENDING).exists():
            cp.write(work, cp.REPORT, dict(status='stopped', time=time.time(), message=str(error)[:500]))
        raise
