"""Single reviewed Triptych source target for the stock Custom/RoF2 world."""
import copy
import os
from pathlib import Path
import shutil
import tempfile

import client_addons
import client_dll
import inventory_bridge
import matched_release
import modern_bot_bridge
import offline_sources
import opcode_support
import quest_sync
import server_ferry
import source_updates as su
import world_checkpoint as cp
import world_sql

COMMIT = 'b527d055896428979641ab3d8a36b3d167af0278'
PET_RELEASE = '715176a913f87d38ac147c3f54c14957663de000'
PREVIOUS = 'ae16ef07c06e1586ada1188114f30c2a1a9b6773'
PLAYABLE = (PREVIOUS, PET_RELEASE, COMMIT)
BASE = '8dd1cd0cf4ac092cc746348fa0d51a34808b43e7'
# SHA-256 over path -> SHA-256 after all reviewed Android adaptations.
TREE = '1299bca3c28790b316c92414485b9f2eaaf6dda515cf2f245a1ac148d87bbcc6'
MATCHED_DLL = '537c46d2311043d2afff3f2f21f8dfb03eee2bf9d64d0f7435ebbc7d891d7869'
BUNDLE = 'builds/world-' + COMMIT[:12]
GIB = 1024**3


def supported(engine):
    return (engine.profile == 'custom' and getattr(engine, 'instance', 'custom') == 'custom'
            and getattr(engine, 'client_kind', 'rof2') == 'rof2'
            and matched_release.eligible(engine))


def check_origin(engine):
    if not supported(engine):
        raise ValueError('Update World supports the stock Triptych Custom RoF2 world')
    matched_release.require_complete(engine)
    if not engine.config.get('database_imported') or not (engine.work/'maps/base').is_dir():
        raise ValueError('Complete the existing world setup before using Update World')
    engine._local_client()
    if (getattr(engine, 'source_recovery_error', '') or getattr(engine, 'custom_deployment_recovery_error', '')
            or cp.confined(engine.work, 'backups/gameplay-rules-pending.json').exists()):
        raise ValueError('Finish pending recovery before updating this world')
    validate_settings(engine)
    if not cp.confined(engine.work, 'database/mysql').is_dir():
        raise ValueError('Existing database required')


def validate_settings(engine):
    # Never point a candidate migration at an external or a different database.
    cfg = cp.read(engine.work, 'server/eqemu_config.json') or cp.read(engine.work, 'eqemu_config.json', {})
    server = cfg.get('server', {})
    login = cp.read(engine.work, 'server/login.json', {})
    for db in [server.get('database'), login.get('database'),
               *(server[name] for name in ('content_database','qsdatabase') if name in server)]:
        if (not db or db.get('host') not in ('127.0.0.1', 'localhost', '::1')
                or str(db.get('port')) != str(engine.config['db_port'])
                or db.get('db') != engine.config['database']):
            raise ValueError('Server configuration must use this world’s local database')


def qualify(root, check):
    # Runs in an isolated candidate. Never adapt a live checkout in preflight.
    server = root/'Release-NMS-Server'
    if su._read(root/'trasc-source.json').get('commit') != COMMIT:
        raise ValueError('The download did not resolve to the reviewed Triptych revision')
    if offline_sources.custom_missing(root):
        raise ValueError('The Triptych archive is missing offline dependencies')
    server_ferry.prepare(server)
    if not modern_bot_bridge.prepare(server, 'custom'):
        raise ValueError('Offline bot creation is unavailable')
    if not inventory_bridge.prepare(server, 'custom'):
        raise ValueError('Second-screen Move would be unavailable')
    world_sql.prepare(server)
    entries = su.inventory(root, check)
    if su.identity({p: v['sha256'] for p, v in entries.items()}) != TREE:
        raise ValueError('Triptych inputs differ from the pinned target. Local changes were preserved.')
    return entries


def stage_source(engine):
    work = engine.work
    previous = cp.read(work, 'server/bin/build-info.json', {})
    matched = cp.read(work, 'logs/matched-release.json', {})
    rev = previous.get('source', {}).get('commit') or previous.get('source_commit')
    if not rev and matched.get('installed', {}).get('server/bin/build-info.json') == su._digest(work/'server/bin/build-info.json'):
        rev = matched.get('source_commit')
    if rev not in (BASE, *PLAYABLE):
        raise ValueError('Unknown or newer deployment. Automatic downgrade refused.')
    for name, digest in previous.get('binaries', {}).items():
        if Path(name).name != name:
            raise ValueError('Invalid binary receipt')
        path = cp.confined(work, 'server/bin/'+name)
        if not path.is_file() or su._digest(path, engine.check_cancel) != digest:
            raise ValueError('Preserving modified or missing server binary: ' + name)
    current = cp.confined(work, 'sources/current')
    src = cp.read(work, 'sources/current/trasc-source.json', {})
    if current.exists():
        if (current/'.git').exists():
            raise ValueError('A local Git checkout requires manual source review')
        if src.get('commit') not in (BASE, *PLAYABLE):
            raise ValueError('Imported source has an unrecognized revision. Preserve it in Troubleshooting.')
        entries = su.inventory(current, engine.check_cancel)
        if src['commit'] in (BASE, PREVIOUS, PET_RELEASE):
            managed = cp.read(work, 'sources/managed-source.json', {})
            if managed.get('entries') != entries or managed.get('source') != src:
                raise ValueError('Older source contains local changes or has no confirmed baseline')
    candidate = copy.copy(engine)
    candidate.work = cp.confined(work, BUNDLE)
    candidate.config = dict(engine.config)
    candidate.log_path = engine.log_path
    candidate.processes = {}
    candidate.db = None
    candidate.config_path = candidate.work/'settings.json'
    candidate._client_dll_input_cache = {}
    for folder in ('sources', 'server', 'logs', 'builds', 'run', 'backups'):
        cp.confined(candidate.work, folder).mkdir(parents=True, exist_ok=True)
    root = cp.confined(candidate.work, 'sources/current')
    if src.get('commit') == COMMIT:
        # Reuse the device's download, including a preexisting ferry/bot build.
        # A separate copy isolates adapter changes and rejects any unreviewed edits.
        if not root.exists() or cp.read(candidate.work, 'source-key.json', {}).get('key') != su.identity(entries):
            with tempfile.TemporaryDirectory(dir=candidate.work) as temp:
                temp_root = Path(temp)/'copy'
                shutil.copytree(current, temp_root, symlinks=True)
                qualify(temp_root, engine.check_cancel)
                if root.exists():
                    shutil.rmtree(root)
                os.replace(temp_root, root)
                cp.write(candidate.work, 'source-key.json', {'key': su.identity(entries)})
    elif not root.exists():
        with tempfile.TemporaryDirectory(dir=candidate.work) as temp:
            target, marker = su._candidate(engine, Path(temp)/'fetch',
                                            {'url': matched_release.TRIPTYCH_REPOSITORY, 'ref': COMMIT})
            qualify(target, engine.check_cancel)
            os.replace(target, root)
    candidate._world_entries = qualify(root, engine.check_cancel)
    return candidate


def ready_build(candidate, folder):
    from engine import BINARIES
    try:
        info = su._read(folder/'build-info.json')
        if (info['source']['commit'] != COMMIT or info['runtime_identity'] != su.custom_runtime_identity(candidate)
                or info.get('world_target') != TREE
                or info['source_tree_sha256'] != su.identity(candidate._world_entries)
                or info['inventory_bridge'] != inventory_bridge.metadata('custom')
                or info['bot_creation_bridge'] != modern_bot_bridge.metadata('custom', strict=True)
                or not info.get('ferry_support') or set(info['binaries']) != set(BINARIES)
                or info['zone_sha256'] != info['binaries']['zone']):
            return False
        return all(not (folder/name).is_symlink() and su._digest(folder/name, candidate.check_cancel) ==
                   info['binaries'][name] for name in BINARIES)
    except (KeyError, ValueError, OSError, TypeError):
        candidate.check_cancel()
        return False


def build(engine, candidate):
    staged = candidate.work/'server/bin.staged'
    for folder in (engine.work/'server/bin', engine.work/'server/bin.staged', staged):
        if ready_build(candidate, folder):
            return folder, 'reused'
    candidate._world_target = TREE
    try:
        candidate.build({'jobs': engine.config['jobs']})
    finally:
        log = candidate.work/'logs/server-build.log'
        if log.is_file():
            shutil.copyfile(log, engine.work/'logs/world-build.log')
    if not ready_build(candidate, staged) or su.inventory(candidate.source_root(), engine.check_cancel) != candidate._world_entries:
        raise ValueError('Build did not preserve the reviewed inputs and all Android features')
    return staged, 'built'


def plan_files(engine, candidate, *, initial=False):
    root = candidate.source_root()
    work = engine.work
    active = cp.read(work, cp.ACTIVE) or cp.read(work, 'logs/matched-release.json', {})
    base = active.get('upstream', active.get('installed', {}))
    client = engine._local_client()
    locked = set(client_addons.policy(engine)['locked'])
    targets = {}
    records = {}
    keep = []
    actions = []
    nms = []
    counts = {}
    roots = set()

    def add(group, source, dest, lock=False):
        name = dest.relative_to(work).as_posix()
        if not name.startswith(('server/', 'client/current/')):
            raise ValueError('Configured path outside the recoverable world: ' + name)
        cp.confined(work, name)
        expected = candidate._world_entries[source.relative_to(root).as_posix()]['sha256']
        if name in targets:
            if targets[name] != expected:
                raise ValueError('Overlapping content targets: ' + name)
            return
        targets[name] = expected
        current = su._digest(dest, engine.check_cancel) if dest.exists() else None
        state = 'verified'
        if current != expected:
            if lock or (current is not None and current != base.get(name) and not (initial and group == 'nms')):
                if group == 'opcodes' or current is None:
                    raise ValueError('Required file locked or locally modified: ' + name)
                state = 'locked' if lock else 'local edit'
                keep.append(name)
            else:
                state = 'updated' if current else 'installed'
                actions.append((source, dest, current))
        records[name] = current if state in ('locked', 'local edit') else expected
        if group == 'nms':
            nms.append({'file': dest.relative_to(client).as_posix(), 'state': state})
        table = counts.setdefault(group, {})
        table[state] = table.get(state, 0) + 1

    for group in quest_sync._groups(engine, root):
        folder = group['source']
        roots.add(group['destination'].relative_to(work).as_posix() + '/')
        for source in sorted(folder.rglob('*')):
            engine.check_cancel()
            relative = source.relative_to(folder)
            if relative.parts[0] not in group['exclude'] and source.is_file():
                add(group['name'], source, group['destination']/relative)
    # Only retire proven upstream quest files in the configured destinations.
    for name, old in base.items():
        if (name in targets or not name.startswith('server/') or not any(name.startswith(x) for x in roots)
                or name.startswith(('server/bin/', 'server/shared/'))):
            continue
        dest = cp.confined(work, name)
        if dest.is_file():
            if su._digest(dest, engine.check_cancel) == old:
                actions.append((None, dest, old))
            else:
                keep.append(name)
    opcodes = opcode_support._custom_sources(engine, root/'Release-NMS-Server')
    if set(opcodes) != set(opcode_support.NAMES):
        raise ValueError('Incomplete target opcode set')
    layout = opcode_support._layout(engine)
    for name, source in opcodes.items():
        add('opcodes', source, opcode_support._destination(engine, layout, name))
    overlay = client_addons.overlay(candidate)
    for f in sorted(overlay.rglob('*')):
        if f.is_file():
            relative = f.relative_to(overlay).as_posix()
            if f.name.lower() in client_addons.PROTECTED or f.name.lower() == 'dinput8.dll':
                raise ValueError('Invalid NMS file in pinned source')
            add('nms', f, client_addons.target_path(client, relative), relative.casefold() in locked)
    if len(nms) != 44:
        raise ValueError('Incomplete NMS inventory')
    return dict(upstream=targets, installed=records, preserved=keep, nms=nms, counts=counts,
                removed=sum(src is None for src, _, _ in actions)), actions


def plan_dll(engine, candidate):
    """Prefer fresh local output. Keep a verified prebuilt only for this exact ABI."""
    client = engine._local_client()
    path = client_addons.target_path(client, 'dinput8.dll')
    receipt = cp.read(engine.work, 'logs/client-dll-deploy.json', {})
    # SDK, if installed, participates in the local compiler identity.
    sdk = engine.work/'client/toolchain/sdk.json'
    copy_to = cp.confined(candidate.work, 'client/toolchain/sdk.json')
    if sdk.is_file():
        copy_to.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(sdk, copy_to)
    else:
        copy_to.unlink(missing_ok=True)
    identity = client_dll.source_identity(candidate)
    source = dict(client_dll._identity_summary(identity), available=True)
    actual = client_dll._freshness(receipt, path, source)
    if actual['state'] == 'current':
        client_dll.validate_dll(path)
        return 'current'
    if (actual.get('hash_verified') and receipt['sha256'] == MATCHED_DLL
            and actual.get('source_commit') == BASE):
        client_dll.validate_dll(path)
        return 'compatible package'
    if path.exists() and not actual.get('hash_verified'):
        raise ValueError('Preserving an unrecognized local DLL. Review its origin in Troubleshooting.')
    if 'dinput8.dll' in client_addons.policy(engine)['locked']:
        raise ValueError('The locked DLL is not compatible with this world')
    staged = cp.read(engine.work, 'builds/client-dll-staged/build.json', {})
    if client_dll._freshness(staged, engine.work/'builds/client-dll-staged/dinput8.dll', source)['state'] == 'current':
        return 'deploy'
    package_dll(engine)
    return 'install package'


def package_dll(engine):
    # No downgrade of the server or quest set. Extract only the DLL and
    # provenance during activation. The existing matched archive can be reused.
    pin = matched_release.pin()
    if pin['source_commit'] != BASE:
        raise ValueError('No reviewed fallback DLL for this revision')
    matched_release.cache_package(engine, pin)
    package, manifest = matched_release._verified(engine, pin)
    meta = su._read(package/'verification/client-build.json')
    if (meta.get('sha256') != MATCHED_DLL or manifest['files'].get('client/dinput8.dll') != MATCHED_DLL
            or meta.get('source_identity', {}).get('commit') != BASE):
        raise ValueError('Package does not contain the compatible Triptych DLL')
    client_dll.validate_dll(package/'client/dinput8.dll')
    return package, pin, meta


def install(engine, candidate, binaries, actions, dll):
    work = engine.work
    current = work/'sources/current'
    # First install already has the verified tree and compiler output in this empty world.
    if candidate.work != engine.work:
        if current.exists():
            shutil.rmtree(current)
        shutil.copytree(candidate.source_root(), current)
    if su.remember(engine) != candidate._world_entries:
        raise ValueError('Activated source failed verification')
    world_sql.install_checks(engine)
    if binaries != work/'server/bin':
        cp.confined(work,'server/bin').mkdir(exist_ok=True)
        from engine import BINARIES
        for name in (*BINARIES, 'build-info.json'):
            engine.check_cancel()
            shutil.copy2(binaries/name, cp.confined(work, 'server/bin/'+name))
    if not ready_build(candidate, work/'server/bin') or not inventory_bridge.deployed(engine):
        raise ValueError('Installed server or Move adapter failed verification')
    for src, dest, previous in actions:
        engine.check_cancel()
        if (su._digest(dest) if dest.exists() else None) != previous:
            raise ValueError('Content changed during the update: ' + dest.name)
        if src is None:
            dest.unlink()
        else:
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)
    if dll == 'deploy':
        client_dll.deploy_dll(engine, {})
    elif dll == 'install package':
        package, pin, meta = package_dll(engine)
        client = engine._local_client()
        dest = client_addons.target_path(client, 'dinput8.dll')
        engine._apply_client_changes(client, {dest: package/'client/dinput8.dll'})
        manifest = 'logs/matched-client-source-manifest.json'
        matched_release._replace(package/'verification/client-source-manifest.json',
                                 cp.confined(work, manifest), 0o600)
        meta.update(file=dest.relative_to(work).as_posix(), source_manifest=manifest,
                    matched_release_sha256=pin['sha256'])
        cp.write(work, 'logs/client-dll-deploy.json', meta)
    # The installed world's configuration already supplies the ports, directories
    # and account policy. Do not regenerate local settings from default values.
    for name in ('shared', 'logs', 'export'):
        cp.confined(work, 'server/'+name).mkdir(exist_ok=True)
