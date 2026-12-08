"""Reviewed, reversible repairs for Triptych's runtime opcode files only."""
import os
from pathlib import Path
import secrets
import shutil
import stat
import time

import custom_deployment as dep

KIND = 'opcode_repair'
MAX_FILES = 64
MAX_BYTES = 8 * 1024**2


def _ready(engine):
    dep.require_custom(engine)
    dep.require_stopped(engine)
    for relative in ('backups/matched-update/pending.json', 'run/source-update.json',
                     'run/custom-build-stage.json', dep.RECOVERY + '/journal.json',
                     dep.RECOVERY + '/journal.events'):
        if dep.confined(engine, engine.work / relative).exists():
            raise ValueError('Finish or recover the pending deployment before changing opcodes.')


def _config(engine):
    runtime, config, _ = dep._configuration(engine)
    return dep.identity([str(runtime), config])


def _hash(engine, path):
    path = dep.confined(engine, path)
    if not path.exists():
        return None
    if not path.is_file() or path.stat().st_size > MAX_BYTES:
        raise ValueError('Expected an ordinary opcode file no larger than 8 MiB.')
    return dep.digest(path, lambda: dep.check(engine))


def _check_op(engine, op, restoring=False):
    import opcode_support as support
    name = op['name']
    if not isinstance(name, str) or Path(name).name != name or not support.is_opcode(name):
        raise ValueError('Invalid opcode filename.')
    target = dep.confined(engine, support.target(engine, name), True)
    if str(target) != op['target'] or _hash(engine, target) != op['after' if restoring else 'before']:
        raise ValueError('An opcode destination changed. Check the files again before continuing.')
    if restoring and op['before'] is not None and _hash(engine, op['backup']) != op['before']:
        raise ValueError('The protected opcode backup has changed. No files were restored.')
    for key in ('temp', 'restore_temp'):
        if op.get(key) and dep.confined(engine, op[key]).exists():
            raise ValueError('A reserved opcode recovery path is already occupied.')
    return target


def _latest(engine):
    path = dep.confined(engine, dep._manifest_path(engine, KIND))
    return dep.read(engine, path) if path.exists() else None


def _restore_plan(engine):
    _ready(engine)
    latest = _latest(engine)
    if not latest:
        raise ValueError('There is no completed opcode repair to restore.')
    token = dep._token(latest['token'])
    record = dep.read(engine, dep._base(engine) / 'history' / token / 'manifest.json')
    if (dep.identity(record) != latest['sha256'] or record['token'] != token or record['kind'] != KIND
            or record['config_sha256'] != _config(engine) or not 1 <= len(record['operations']) <= MAX_FILES):
        raise ValueError('The opcode backup or server configuration changed. Check the files again.')
    dep._validate_journal(engine, record)
    for op in record['operations']:
        _check_op(engine, op, restoring=True)
    return record


def restore_info(engine):
    """Read-only. A stale receipt never prevents inspection or a fresh repair."""
    unavailable = dict(can_restore=False, restore_token=None, restore_count=0)
    if engine.profile != 'custom':
        return unavailable
    try:
        if not dep.confined(engine, dep._manifest_path(engine, KIND)).exists():
            return unavailable
        record = _restore_plan(engine)
        return dict(can_restore=True, restore_token=record['token'], restore_count=len(record['operations']))
    except (KeyError, OSError, TypeError, ValueError, AttributeError) as error:
        dep.check(engine)
        return dict(unavailable, restore_detail='Previous repair cannot be undone right now. ' + str(error))


def _confirmed(engine, args):
    dep.require_custom(engine)
    if args.get('__profile', 'custom') != 'custom':
        raise ValueError('World profile changed. Check the files again.')
    if args.get('confirm') is not True or not isinstance(args.get('token'), str) or not args['token']:
        raise ValueError('Review and confirm the opcode changes before continuing.')


def _plan(engine, args):
    import opcode_support as support
    selected = args.get('files')
    if (not isinstance(selected, list) or not 1 <= len(selected) <= MAX_FILES
            or any(not isinstance(name, str) for name in selected) or len(set(selected)) != len(selected)):
        raise ValueError('Select the individual opcode files to repair.')
    config = _config(engine)
    report = support.scan(engine)
    if report.get('profile', 'custom') != 'custom' or not report['can_repair'] or report['token'] != args['token']:
        raise ValueError('The opcode review changed. Check the files again before repairing.')
    rows = {row['name']: row for row in report['files']}
    token = secrets.token_hex(16)
    history = dep.confined(engine, dep._base(engine) / 'history' / token)
    operations, directories, size = [], [], 0
    for index, name in enumerate(selected):
        row = rows.get(name)
        if not row or not row['repairable'] or row['status'] not in ('changed', 'missing'):
            raise ValueError('Only missing or changed files from this review can be repaired.')
        source = dep.confined(engine, engine.work / dep.name(row['source']))
        relative = source.relative_to(engine.work).parts
        if (source.name != name or not (relative[:2] == ('sources', 'current') or
                (len(relative) > 2 and relative[0] == 'builds' and relative[1].startswith('matched-')))
                or _hash(engine, source) != row['sha256'] or not source.stat().st_size):
            raise ValueError('The opcode source changed. Check the files again.')
        target = dep.confined(engine, engine.work / dep.name(row['target']), True)
        before = row['installed_sha256']
        op = dict(name=name, source=str(source), target=str(target), before=before, after=row['sha256'],
                  temp=str(target.with_name('.' + target.name + '.trasc-deploy-' + token)),
                  backup=str(history / (str(index) + '.original')) if before else None,
                  restore_temp=str(target.with_name('.' + target.name + '.restore-' + token)) if before else None)
        _check_op(engine, op)
        if before:
            details = target.stat()
            op.update(mode=stat.S_IMODE(details.st_mode), modified=details.st_mtime)
            size += details.st_size
        operations.append(op)
        size += source.stat().st_size
        for parent in reversed(target.parents):
            if not parent.exists() and str(parent) not in directories:
                directories.append(str(dep.confined(engine, parent, True)))
    if shutil.disk_usage(engine.work).free < size + 8 * 1024**2:
        raise ValueError('Not enough free space to save the original opcodes and repair them.')
    record = dict(format=dep.FORMAT, profile='custom', kind=KIND, token=token, phase='applying',
                  started=time.time(), operations=operations, created_directories=directories,
                  config_sha256=config)
    dep._validate_journal(engine, record)
    return history, record


def apply(engine, args):
    _confirmed(engine, args)
    with dep.lease(engine):
        _ready(engine)
        history, record = _plan(engine, args)
        journal = dep._base(engine) / 'journal.json'
        latest = dep._manifest_path(engine, KIND)
        previous = _latest(engine)
        dep._mkdir(engine, history)
        for op in record['operations']:
            dep.check(engine)
            if op['before']:
                dep._copy(engine, op['target'], op['backup'], op['before'])
                Path(op['backup']).chmod(0o400)
        dep._fsync(history)
        _ready(engine)
        if record['config_sha256'] != _config(engine):
            raise ValueError('Server configuration changed. Check the files again.')
        for op in record['operations']:
            _check_op(engine, op)
        active = dict(record, old_manifest=previous)
        dep.atomic(engine, journal, active)
        try:
            for op in record['operations']:
                dep.check(engine)
                dep.require_stopped(engine)
                target = _check_op(engine, op)
                temp = Path(op['temp'])
                dep._copy(engine, op['source'], temp, op['after'])
                temp.chmod(op.get('mode', 0o644) & 0o777)
                if _hash(engine, target) != op['before'] or _config(engine) != record['config_sha256']:
                    raise ValueError('The opcode destination changed during repair.')
                dep.check(engine)
                dep.require_stopped(engine)
                os.replace(temp, target)
                dep._fsync(target.parent)
            for op in record['operations']:
                _check_op(engine, op, restoring=True)
            dep.check(engine)
            dep.atomic(engine, history / 'manifest.json', record)
            dep.atomic(engine, latest, {'token': record['token'], 'sha256': dep.identity(record)})
            dep.atomic(engine, journal, dict(active, phase='committed'))
        except BaseException:
            dep._rollback(engine, active)
            raise
        dep._remove_journal(engine)
        count = len(record['operations'])
        label = 'file' if count == 1 else 'files'
        return f"Repaired {count} opcode {label}. You can undo this repair in Opcodes."


def restore(engine, args):
    _confirmed(engine, args)
    with dep.lease(engine):
        record = _restore_plan(engine)
        if record['token'] != args['token']:
            raise ValueError('The latest opcode repair changed. Review it again.')
        dep.check(engine)
        _ready(engine)
        # Commit the entire undo intent before the first mutation. Rollback is
        # idempotent and completes on next startup if Android kills the process.
        dep.atomic(engine, dep._base(engine) / 'journal.json', record)
        dep._rollback(engine, record)
        return 'Undid the last opcode repair. New files were removed and original files restored.'
