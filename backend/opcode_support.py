"""Resolve the server's patch and opcode files without crawling development tools."""
import os
from pathlib import Path
import secrets
import re

import custom_deployment as dep
import takp_runtime
import traditional_content


# The same two source directories feed scripts/compose-matched-release.py.
# EQExtractor2 has its own, incompatible patch_SoD.conf with the same basename.
PATCH_DIR = 'utils/patches'
LOGIN_DIR = 'loginserver/login_util'
TOOL_DIR = 'utils/EQExtractor2/EQExtractor2'
RECEIPT = 'logs/matched-release.json'
NAMES = ('patch_Titanium.conf', 'patch_SoF.conf', 'patch_SoD.conf', 'patch_UF.conf',
         'patch_RoF.conf', 'patch_RoF2.conf', 'opcodes.conf', 'mail_opcodes.conf',
         'login_opcodes.conf', 'login_opcodes_sod.conf', 'login_opcodes_larion.conf')
MAX_SIZE = 4 * 1024**2


def is_opcode(name):
    return isinstance(name, str) and bool(re.fullmatch(
        r'(?:patch_[a-zA-Z0-9_-]{1,64}|(?:mail_|chat_)?opcodes|login_opcodes(?:_[a-zA-Z0-9_-]{1,32})?)\.conf', name))


def _relative(engine, path):
    return path.relative_to(engine.work).as_posix()


def _digest(engine, path):
    path = dep.confined(engine, path)
    if not path.exists():
        return None
    if not path.is_file() or path.stat().st_size > MAX_SIZE:
        raise ValueError('Expected an ordinary opcode file under 4 MB at ' + _relative(engine, path))
    return dep.digest(path, lambda: dep.check(engine))


def _root(engine):
    root = dep.confined(engine, engine.work / 'sources/current')
    nested = dep.confined(engine, root / 'Release-NMS-Server')
    return nested if nested.is_dir() else root


def _layout(engine, allow_default=False):
    dep.require_custom(engine)
    if allow_default and not any((engine.work / name).exists() for name in ('server/eqemu_config.json', 'eqemu_config.json')):
        return engine.work / 'server', {}
    root, _, server = dep._configuration(engine)
    if not isinstance(server.get('directories', {}), dict) or not isinstance(server.get('files', {}), dict):
        raise ValueError('Check the server directories and files in eqemu_config.json.')
    return root, server


def _destination(engine, layout, name):
    if not is_opcode(name):
        raise ValueError('Invalid runtime opcode filename')
    root, server = layout
    group = 'patches' if name.startswith('patch_') else 'opcodes'
    directory = server.get('directories', {}).get(group, '.')
    if not isinstance(directory, str) or not directory.strip():
        raise ValueError('Invalid configured ' + group + ' directory')
    relative = Path(directory) / name
    # UCS loads mail_opcodes from the server path. Explicit files entries
    # take precedence over default directory placements for these two files.
    if name in ('opcodes.conf', 'mail_opcodes.conf'):
        override = server.get('files', {}).get(name[:-5])
        if override is not None:
            if not isinstance(override, str) or Path(override).name != name:
                raise ValueError('Review the custom filename for ' + name + ' in eqemu_config.json.')
            relative = Path(override)
    if '..' in relative.parts or any(c in str(relative) for c in ('\\', '\0', '\r', '\n')):
        raise ValueError('Unsafe opcode directory for ' + name)
    dest = dep.confined(engine, root / relative, True)
    if not dest.is_relative_to(engine.work / 'server') and not (root == engine.work and dest.parent == root):
        raise ValueError('Opcode files must stay inside this server directory.')
    return dest


def target(engine, name):
    return _destination(engine, _layout(engine), name)


def _custom_sources(engine, root):
    result = {}
    for directory in (PATCH_DIR, LOGIN_DIR):
        folder = dep.confined(engine, root / directory)
        if not folder.is_dir():
            continue
        for path in folder.iterdir():
            dep.check(engine)
            if not is_opcode(path.name):
                continue
            if path.name in result:
                raise ValueError('Two runtime sources provide ' + path.name + '. Review ' + PATCH_DIR + ' and ' + LOGIN_DIR + '.')
            if len(result) >= 64:
                raise ValueError('Too many opcode files in the server source.')
            result[path.name] = dep.confined(engine, path)
    return result


def install_missing(engine):
    """First deployment only seeds missing runtime files. Never replace edits here."""
    layout = _layout(engine, allow_default=True)
    sources = _custom_sources(engine, _root(engine))
    pairs = [(source, _destination(engine, layout, name)) for name, source in sources.items()]
    for source, dest in pairs:
        dep.check(engine)
        if dest.exists():
            continue
        sha = _digest(engine, source)
        if not sha or source.stat().st_size == 0:
            raise ValueError('Invalid server opcode source ' + source.name)
        # A cancelled first deployment must not leave a partial .conf file
        # which would be mistaken for an intentional local edit on retry.
        temp = dest.with_name('.' + dest.name + '.seed-' + secrets.token_hex(8))
        try:
            dep._copy(engine, source, temp, sha)
            dep.check(engine)
            if not dep.confined(engine, dest, True).exists():
                os.replace(temp, dest)
                dep._fsync(dest.parent)
        finally:
            temp.unlink(missing_ok=True)


def _matched(engine):
    path = dep.confined(engine, engine.work / RECEIPT)
    import world_checkpoint
    receipt = world_checkpoint.active(engine)
    if receipt:
        world_checkpoint.validate_binding(engine, receipt)
    elif not path.exists():
        return {}, None
    else:
        receipt = dep.read(engine, path)
    if not isinstance(receipt, dict) or not isinstance(receipt.get('installed'), dict):
        raise ValueError('The installed matched release receipt cannot be read. Review the matched server.')
    hashes = {}
    for relative, sha in receipt['installed'].items():
        name = Path(relative).name
        if not relative.startswith('server/') or not is_opcode(name):
            continue
        if name in hashes or not dep._valid_sha(sha):
            raise ValueError('Invalid matched release opcode entry for ' + name)
        hashes[name] = sha
    if not hashes:
        raise ValueError('The matched release has no opcode inventory. Review the matched server.')
    if len(hashes) > 64:
        raise ValueError('Too many entries in the matched release opcode inventory.')
    return hashes, receipt


def _custom_plan(engine):
    root = _root(engine)
    layout = _layout(engine)
    hashes, receipt = _matched(engine)
    imported = _custom_sources(engine, root)
    label = 'Imported Triptych server'
    cache = None
    if receipt:
        label = 'Active world' if receipt.get('checks') else 'Installed matched release'
        sha = receipt.get('release_sha256')
        if dep._valid_sha(sha):
            cache = dep.confined(engine, engine.work / 'builds' / ('matched-' + sha[:16]))
        revision = receipt.get('source_commit')
    else:
        if 'patch_RoF2.conf' not in imported:
            raise ValueError('Import the complete Triptych server source with utils/patches/patch_RoF2.conf, or review the matched server.')
        marker = dep.confined(engine, engine.work / 'sources/current/trasc-source.json')
        revision = dep.read(engine, marker).get('commit') if marker.exists() else None
        build = dep.confined(engine, engine.work / 'server/bin/build-info.json')
        if revision and build.exists():
            deployed = dep.read(engine, build).get('source', {}).get('commit')
            if deployed and revision != deployed:
                raise ValueError('The imported server revision differs from the deployed build. '
                                 'Review the server source before comparing or repairing opcodes.')
    if isinstance(revision, str) and re.fullmatch('[a-fA-F0-9]{40}', revision):
        label += ' · ' + revision[:12]
    names = set(hashes or imported)
    # A partial copy of the pinned checkout must not silently narrow its inventory.
    if not receipt and revision:
        import matched_release
        if revision == matched_release.pin()['source_commit']:
            names.update(NAMES)
    plan = []
    for name in sorted(names):
        source = imported.get(name)
        expected = hashes.get(name)
        if expected:
            group = 'patches' if name.startswith('patch_') else 'opcodes'
            choices = ([cache / group / name] if cache else []) + ([source] if source else [])
            source = next((candidate for candidate in choices if _digest(engine, candidate) == expected), None)
        ignored = []
        if name.startswith('patch_'):
            other = root / TOOL_DIR / name
            if not any(p.is_symlink() for p in (root/'utils',root/'utils/EQExtractor2',other.parent,other)) and other.is_file():
                ignored.append(_relative(engine, other))
        plan.append((name, source, _destination(engine, layout, name), expected, ignored))
    return label, plan


def _plan(engine):
    if engine.profile == 'custom':
        return _custom_plan(engine)
    root = dep.confined(engine, engine.work / 'sources/current')
    if engine.profile == 'traditional':
        pairs = traditional_content.assets_plan(root)
        label = 'Traditional server source'
    elif engine.profile == 'takp':
        pairs = {name: root / path for name, path in takp_runtime.ASSETS.items()}
        label = 'TAKP server source'
    else:
        raise ValueError('Unknown world profile')
    return label, [(path.name, dep.confined(engine, path), dep.confined(engine, engine.work / 'server/assets' / relative, True), None, [])
                   for relative, path in sorted(pairs.items()) if is_opcode(path.name)]


def watch_paths(engine, report):
    """Persist the exact verified files so Play need not enumerate source trees."""
    watched = {row['target'] for row in report['files']}
    for row in report['files']:
        path = row['source']
        if path and path != RECEIPT:
            watched.add(path)
            if path.startswith('sources/current/'):
                watched.add(str(Path(path).parent))
    if engine.profile == 'custom' and not (engine.work / RECEIPT).exists():
        root = _root(engine)
        watched.update(_relative(engine, root / directory) for directory in (PATCH_DIR, LOGIN_DIR))
    return sorted(watched)


def scan(engine, args=None, *, history=True):
    if (args or {}).get('__profile', engine.profile) != engine.profile:
        raise ValueError('World profile changed. Check opcodes again.')
    dep.check(engine)
    files = []
    label = 'Server opcode files'
    config_id = None
    error = ''
    try:
        if engine.profile == 'custom':
            config_id = dep.identity(dep._configuration(engine)[1])
        label, plan = _plan(engine)
        if not plan:
            raise ValueError('No comparable opcode files were found. Review the server source for this world.')
        for name, source, dest, expected, ignored in plan:
            dep.check(engine)
            if source is not None:
                actual = _digest(engine, source)
                if not actual or not source.stat().st_size or expected and actual != expected:
                    raise ValueError('The opcode source is missing, empty or changed during inspection. Check ' + name)
                expected = actual
            stored = _digest(engine, dest)
            status = ('unavailable' if not expected else 'matching' if expected == stored else
                      'missing' if stored is None else 'changed')
            files.append(dict(name=name, source=_relative(engine, source) if source else RECEIPT if expected else '',
                              target=_relative(engine, dest), sha256=expected, installed_sha256=stored,
                              status=status, ignored=ignored,
                              detail=('Only the release checksum is available locally.' if not source and expected else
                                      'Missing from the imported server source.' if not expected else ''),
                              repairable=engine.profile=='custom' and
                              source is not None and status in ('changed', 'missing')))
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        dep.check(engine)
        error = str(exc)
    counts = {state: sum(r['status']==state for r in files) for state in ('matching','changed','missing','unavailable')}
    state = 'review' if error or counts['unavailable'] else 'attention' if counts['missing'] or counts['changed'] else 'current'
    detail = error or (f"All {len(files)} opcode and patch files match." if state=='current' else
                       f"{counts['matching']} match, {counts['missing']} missing, {counts['changed']} different.")
    if counts['unavailable']:
        detail += ' The source is incomplete. Review the server source before repairing.'
    if engine.profile == 'custom' and any(r['status'] in ('changed','missing') and not r['repairable'] for r in files):
        detail += ' Matching source files are not cached. Review the matched server package.'

    result = dict(profile=engine.profile, source_label=label, detail=detail, state=state, files=files, counts=counts,
                  can_repair=state=='attention' and any(r['repairable'] for r in files),
                  token=dep.identity([engine.profile, label, files, state, config_id]),
                  can_restore=False, restore_token=None, restore_count=0)
    if history and engine.profile == 'custom':
        import opcode_repair
        try:
            result.update(opcode_repair.restore_info(engine))
        except (ValueError, OSError, TypeError, KeyError) as exc:
            result['restore_detail'] = str(exc)
    return result
