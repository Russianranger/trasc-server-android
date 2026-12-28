"""Cold, per-world checkpoints. The rollback journal is independent of job history.

Only the data roots owned by this transaction can be replaced. The client
runtime, read-only maps, user imports, unrelated backups and build cache are
left in place. Copy and read back an ordered stream, never a RAM-sized ZIP
directory. No hard links into live files.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import signal
import stat
import time

import source_updates as su

ROOT = 'backups/world-update'
PENDING = ROOT + '/pending.json'
ACTIVE = ROOT + '/active.json'
REPORT = ROOT + '/report.json'
LAST = ROOT + '/last-verified.json'
PREVIOUS = ROOT + '/previous.json'
ROOTS = ('database', 'server', 'client/current', 'client/addon-locks.json',
         'sources/current', 'sources/managed-source.json', 'settings.json',
         'setup-progress.json', 'eqemu_config.json', ACTIVE, LAST,
         'logs/matched-release.json', 'logs/matched-client-source-manifest.json',
         'logs/client-dll-deploy.json', 'logs/client-data-sync.json',
         'logs/client-spell-export.json', 'logs/client-spell-test.json',
         'backups/gameplay-rules-pending.json', PREVIOUS,
         'run/traditional-deploy.json', 'run/traditional-stage.json', 'run/traditional-bot-schema.json',
         'run/takp-binaries-swap.json', 'run/takp-assets-swap.json')
MARGIN = 512 * 1024**2
REQUIRED = ('settings.json', 'database/mysql', 'server/bin/world', 'client/current')
PROFILES = ('custom', 'traditional', 'takp')


def require_profile(record, profile):
    if profile not in PROFILES or not isinstance(record, dict) or record.get('profile') != profile:
        raise ValueError('Recovery point belongs to a different world')


def required(record):
    # An independent server can be set up before importing the game client.
    return REQUIRED if record['profile'] == 'custom' or record.get('client', True) else REQUIRED[:-1]


def confined(work, relative):
    if not relative or Path(relative).is_absolute() or Path(relative).as_posix() != relative or relative == '.':
        raise ValueError('Invalid recovery path')
    here = work
    for name in Path(relative).parts:
        if name in ('..', '.', '/') or not name:
            raise ValueError('Invalid recovery path')
        here = here / name
        if here.is_symlink():
            raise ValueError('Linked recovery path: ' + relative)
    return here


def read(work, relative, fallback=None):
    path = confined(work, relative)
    return su._read(path) if path.exists() else fallback


def write(work, relative, value):
    # An interrupted atomic write can leave a regular .new, never follow a link.
    confined(work, relative + '.new')
    su._atomic(confined(work, relative), value)


def quiesce(engine):
    if engine.server_running() and not engine.stop({})['clean_shutdown']:
        raise ValueError('Could not safely stop all zone writers')
    if engine.db is not None:
        if engine.db.poll() is None:
            engine.db.send_signal(signal.SIGTERM)
            engine.db.wait(timeout=90)
        if engine.db.returncode:
            raise ValueError('MariaDB did not shut down cleanly')
        engine.db = None


def walk(root, check=lambda: None):
    def visit(path, name):
        check()
        st = path.lstat()
        if stat.S_ISLNK(st.st_mode):
            if name != 'server/maps' or os.readlink(path) not in ('../maps', str(root/'maps')):
                raise ValueError('Unexpected link in world checkpoint: ' + name)
            # This mount is derived. Recreate the relative link on restore.
            yield name, 'maps', 0, 0
        elif stat.S_ISDIR(st.st_mode):
            yield name, 'dir', stat.S_IMODE(st.st_mode), 0
            for child in sorted(os.listdir(path)):
                yield from visit(path / child, name + '/' + child)
        elif stat.S_ISREG(st.st_mode):
            yield name, 'file', stat.S_IMODE(st.st_mode), st.st_size
        else:
            raise ValueError('World still has a special file: ' + name)
    for name in ROOTS:
        path = confined(root, name)
        if path.exists():
            yield from visit(path, name)


def size(work, check):
    return sum(max(length, 4096) for _, _, _, length in walk(work, check))


def space(work, needed):
    if shutil.disk_usage(work).free < needed + MARGIN:
        raise ValueError('Not enough storage for a verified world backup and recovery')


def transfer_progress(engine, phase, title):
    job = getattr(engine, 'current_job', None)
    if job is None:
        return None
    next_update = 0

    def show(entries, size):
        nonlocal next_update
        now = time.monotonic()
        if now >= next_update:
            job['progress'] = dict(phase=phase, message=f'{title} · {entries:,} entries · {size//1048576:,} MiB')
            next_update = now + 1
    return show


def stream(root, destination=None, check=lambda: None, progress=None):
    h = hashlib.sha256()
    count = total = 0
    for name, kind, mode, length in walk(root, check):
        path = root / name
        if progress:
            progress(count, total)
        h.update(json.dumps([name, kind, mode, length]).encode() + b'\n')
        if destination is not None:
            dest = destination / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            if kind == 'maps':
                dest.symlink_to('../maps', target_is_directory=True)
            elif kind == 'dir':
                dest.mkdir()
                dest.chmod(mode)
            else:
                with path.open('rb') as src, dest.open('xb') as out:
                    while chunk := src.read(1024 * 1024):
                        check()
                        h.update(chunk)
                        out.write(chunk)
                    out.flush()
                    os.fchmod(out.fileno(), mode)
                    os.fsync(out.fileno())
        elif kind == 'file':
            with path.open('rb') as src:
                while chunk := src.read(1024 * 1024):
                    check()
                    h.update(chunk)
        count += 1
        total += length
    if destination is not None:
        # Never recurse through unrelated checkpoints, toolchains or read-only maps.
        parents = {destination}
        for relative in ROOTS:
            path = destination / relative
            if path.is_dir():
                for folder, _, _ in os.walk(path, topdown=False):
                    su._fsync_parent(Path(folder))
            while path != destination:
                path = path.parent
                if path.is_dir():
                    parents.add(path)
        for path in sorted(parents, key=lambda p: -len(p.parts)):
            su._fsync_parent(path)
    return {'sha256': h.hexdigest(), 'entries': count, 'bytes': total}


def location(work, record):
    ident = record.get('id', '')
    if not re.fullmatch('[a-f0-9]{32}', ident) or record.get('profile') not in PROFILES or record.get('format') != 1:
        raise ValueError('Invalid recovery point')
    return confined(work, ROOT + '/' + ident + '/world')


def verify(work, record, check=lambda: None, progress=None):
    root = location(work, record)
    if not root.is_dir() or read(work, ROOT+'/'+record['id']+'/manifest.json') != record:
        raise ValueError('World backup manifest missing or changed')
    if not all(confined(root, name).exists() for name in required(record)):
        raise ValueError('Incomplete world checkpoint')
    if record['profile'] != 'custom':
        cfg = read(root, 'settings.json')
        if cfg.get('profile') != record['profile'] or cfg.get('instance', record['profile']) != record['profile']:
            raise ValueError('Saved settings belong to another world')
    if stream(root, check=check, progress=progress) != record['inventory']:
        raise ValueError('World backup failed read-back verification')
    return root


def create(engine, *, preserve_progress=False, initial_id=None):
    work = engine.work
    profile = engine.profile
    if profile not in PROFILES or getattr(engine, 'instance', profile) != profile:
        raise ValueError('Select a built-in world first')
    record = dict(format=1, profile=profile, id=initial_id or secrets.token_hex(16), created=time.time())
    if profile != 'custom':
        record['client'] = confined(work, 'client/current').exists()
    quiesce(engine)
    if not all(confined(work, name).exists() for name in required(record)):
        raise ValueError('Complete the existing installation before updating')
    space(work, size(work, engine.check_cancel))
    if preserve_progress:
        record["preserve_progress"] = True
    dest = location(work, record)
    su._mkdir_durable(dest.parent)
    dest.mkdir(mode=0o700)
    try:
        record['inventory'] = stream(work, dest, engine.check_cancel,
                                     transfer_progress(engine, 'backup', 'Saving previous world'))
        write(work, ROOT+'/'+record['id']+'/manifest.json', record)
        su._fsync_parent(dest.parent.parent)
        verify(work, record, engine.check_cancel,
               transfer_progress(engine, 'backup', 'Verifying saved world'))
        return record
    except BaseException:
        shutil.rmtree(dest.parent, ignore_errors=True)
        raise


def begin(work, point, action):
    if confined(work, PENDING).exists():
        raise ValueError('An earlier world recovery is pending')
    write(work, PENDING, {'point': point, 'action': action})


def finish(work):
    marker = confined(work, PENDING)
    marker.unlink()
    su._fsync_parent(marker.parent)


def replace(work, record):
    # The immutable point stays intact across repeated process deaths.
    # A pending marker must exist until all restored bytes pass read-back.
    if not confined(work, PENDING).is_file():
        raise ValueError('Missing world recovery journal')
    root = verify(work, record)
    # Resolve every parent before removing anything. Recovery can be repeated
    # even after an interrupted replacement freed only some of the live data.
    for name in ROOTS:
        confined(work, name)
    for name in ROOTS:
        path = confined(work, name)
        if path.is_dir():
            shutil.rmtree(path)
        else:
            path.unlink(missing_ok=True)
    if stream(root, work) != record['inventory'] or stream(work) != record['inventory']:
        raise ValueError('World restoration incomplete. Recovery is still pending.')


def recover(work, profile='custom'):
    pending = read(work, PENDING)
    if pending is None:
        report = read(work, REPORT, {})
        if report.get('status') == 'working':
            write(work, REPORT, dict(status='paused', time=time.time(),
                  message='Interrupted before activation. Tap Update world to reuse verified work.'))
        return False
    require_profile(pending['point'], profile)
    replace(work, pending['point'])
    write(work, REPORT, {'status': 'recovered', 'time': time.time(),
                         'message': 'Interrupted operation reversed. Previous world verified.',
                         'checkpoint': pending['point']['id']})
    finish(work)
    return True


def active(engine):
    if engine.profile != 'custom':
        return None
    record = read(engine.work, ACTIVE)
    if record is None:
        return None
    if (record.get('format') != 1 or record.get('profile') != getattr(engine, 'instance', 'custom')
            or not isinstance(record.get('installed'), dict) or not record.get('installed')
            or not isinstance(record.get('checks'), dict) or not record.get('checks')
            or not record.get('source_commit')):
        raise ValueError('World deployment evidence is incomplete. Verify or restore the world.')
    return record


def validate_binding(engine, record):
    import world_target
    if (record.get('source_commit') not in world_target.PLAYABLE
            or not confined(engine.work, 'server/bin/build-info.json').is_file()
            or read(engine.work, 'server/bin/build-info.json', {}).get('source', {}).get('commit') != record['source_commit']
            or record.get('database') != engine.config.get('database')
            or record.get('database_epoch') != engine.config.get('bot_database_epoch')
            or su._digest(confined(engine.work, 'server/bin/build-info.json')) !=
            record['installed'].get('server/bin/build-info.json')):
        raise ValueError('World has changed since the last verified update. Run Update World again.')


def flush_installed(engine, record, removed):
    # Make a successful activation durable before unlinking the rollback
    # journal. Build caches are reusable scratch data, never a boot dependency.
    work = engine.work
    folders = {work}
    def remember(directory):
        while directory != work and directory not in folders:
            folders.add(directory)
            directory = directory.parent
    for name in (*record['installed'], 'settings.json', 'setup-progress.json',
                 'logs/client-dll-deploy.json', 'logs/client-data-sync.json'):
        engine.check_cancel()
        path = confined(work, name)
        if path.exists():
            with path.open('rb') as stream:
                os.fsync(stream.fileno())
            remember(path.parent)
    for path in removed:
        remember(confined(work, path.relative_to(work).as_posix()).parent)
    for directory in sorted(folders, key=lambda p: -len(p.parts)):
        su._fsync_parent(directory)


def verify_files(engine, record, prefix=''):
    for name, hashed in record['installed'].items():
        if not name.startswith(prefix):
            continue
        path = confined(engine.work, name)
        if not path.is_file() or su._digest(path, engine.check_cancel) != hashed:
            raise ValueError('Installed file changed since verification: ' + name)
