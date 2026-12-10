"""Capture build dependencies at source acquisition and move prepared sources between worlds."""
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import secrets
import shutil
import tempfile
import zipfile

import source_updates as updates
import takp_build
import template_dependencies
import traditional_build as traditional

MANIFEST = 'trasc-prepared-source.json'
WS_PREFIX = 'submodules/websocketpp/'
CUSTOM_CMAKE_SHA = '854bd452a7e528f696ca2b5f9a79c7acdc0b1aa17f40203c2fffd6ee56d89566'
SYSTEM_INCLUDE = Path('/usr/include')
CUSTOM_DEPS = ('libs/luabind/CMakeLists.txt', 'submodules/fmt/CMakeLists.txt', 'submodules/libuv/CMakeLists.txt')


def _pool(engine):
    return traditional._confined(engine, engine.work / 'sources/dependencies' / traditional.WEBSOCKET_TREE_SHA256)


def _verified(engine, path):
    traditional._confined(engine, path)
    return traditional._qualified_websocket(path, engine.check_cancel)


def websocket_tree(engine, root):
    """Only accept an exact pinned tree, whether supplied by source or file picker."""
    for path in (root / 'submodules/websocketpp', _pool(engine)):
        try:
            return path, _verified(engine, path)
        except (ValueError, OSError):
            engine.check_cancel()
    raise ValueError('Import the pinned websocketpp archive or choose Prepare dependencies online.')


def custom_missing(root, metadata=None):
    """Show the precise missing input for the stock Linux build recipe.

    Recast is an unconditional CMake subdirectory with the server target on.
    Stock-only header checks use both known root CMake bytes and origin. A
    different fork may intentionally provide those headers by another route.
    """
    server = root / 'Release-NMS-Server' if (root / 'Release-NMS-Server').is_dir() else root
    required = list(CUSTOM_DEPS)
    cmake = updates._path(server, 'CMakeLists.txt')
    if (cmake.is_file() and cmake.stat().st_size <= 512 * 1024 and
            updates._digest(cmake) == CUSTOM_CMAKE_SHA):
        required.append('submodules/recastnavigation/CMakeLists.txt')
        if metadata is None and (root / 'trasc-source.json').is_file():
            metadata = updates._read(root / 'trasc-source.json')
        metadata = metadata or {}
        origin = metadata.get('prepared_source') or metadata
        import matched_release
        if (isinstance(origin, dict) and origin.get('repo') == matched_release.TRIPTYCH_REPOSITORY
                and origin.get('commit') == matched_release.pin()['source_commit']):
            # The archived Custom runtime uses these headers from the source.
            for prefix, header in [('submodules/cereal/include', 'cereal/cereal.hpp'),
                                   ('submodules/glm', 'glm/glm.hpp'),
                                   ('submodules/websocketpp', 'websocketpp/config/core.hpp'),
                                   ('submodules/websocketpp', 'websocketpp/server.hpp')]:
                if not (SYSTEM_INCLUDE / header).is_file():
                    required.append(prefix + '/' + header)
    return [name for name in required if not updates._path(server, name).is_file()]


def _traditional_recipe(root, engine):
    for name, digest in traditional.SOURCE_HASHES.items():
        path = updates._path(root, name)
        if not path.is_file() or traditional._sha(path, engine.check_cancel, limit=4 * 1024**2) != digest:
            return False
    return True


def _expand_dependency(engine, archive, dest):
    """Support both official codeload formats. Verify content after extraction."""
    if archive.stat().st_size > traditional.MAX_WEBSOCKET_DOWNLOAD:
        raise ValueError('Pinned websocketpp archive exceeds its size limit')
    if not zipfile.is_zipfile(archive):
        traditional._extract_websocket(engine, archive, dest)
        return
    from engine import extract_archive
    wrapper = 'websocketpp-' + traditional.WEBSOCKET_REVISION
    with zipfile.ZipFile(archive) as bundle:
        members = bundle.infolist()
        if len(members) > 600 or len(set(bundle.namelist())) != len(members):
            raise ValueError('Unexpected websocketpp ZIP entry list')
        for member in members:
            name = member.filename.rstrip('/')
            parts = PurePosixPath(name).parts
            if not parts or parts[0] != wrapper or (len(parts) == 1 and not member.is_dir()):
                raise ValueError('Use the websocketpp ZIP for the pinned revision')
            updates._name(name)
    unpack = dest.parent / 'zip'
    extract_archive(archive, unpack, limit=traditional.WEBSOCKET_BYTES)
    _verified(engine, unpack / wrapper)
    os.replace(unpack / wrapper, dest)


def prepare_existing(engine, args, *, online):
    """Repair legacy imports without changing their managed source inventory."""
    from engine import safe_path
    if engine.profile != 'traditional':
        raise ValueError('The separate websocketpp dependency belongs to Traditional EQEmu sources')
    root = engine.source_root()
    if not _traditional_recipe(root, engine):
        raise ValueError('Import a Traditional source supported by the build adapter first')
    pool = _pool(engine)
    pool.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='prepare-', dir=pool.parent) as temporary:
        tmp = Path(temporary)
        if online:
            try:
                websocket_tree(engine, root)
            except ValueError:
                engine.check_cancel()
            else:
                return {'message': 'This source already has the verified websocketpp dependency.'}
            archive = tmp / 'websocketpp.tar.gz'
            traditional._fetch_websocket(engine, archive)
        else:
            archive = safe_path(engine.work / 'incoming', args['file'], True)
        candidate = tmp / 'verified'
        _expand_dependency(engine, archive, candidate)
        engine.check_cancel()
        try:
            _verified(engine, pool)
        except (ValueError, OSError):
            engine.check_cancel()
            if pool.exists():
                os.replace(pool, tmp / 'invalid')
            os.replace(candidate, pool)
            updates._fsync_parent(pool.parent)
    return {'message': 'Verified websocketpp is available for offline builds.', 'revision': traditional.WEBSOCKET_REVISION}


def _current(engine):
    try:
        return engine.source_root()
    except ValueError:
        return None


def prepare_candidate(engine, root, online, *, update=False, metadata=None):
    """Operate on staging only. Existing data-only imports may still be opened."""
    template_dependencies.prepare_candidate(engine, root, update=update)
    current = _current(engine)
    if engine.profile == 'custom':
        missing = custom_missing(root, metadata)
        if missing and (update or (current and not custom_missing(current))):
            raise ValueError('Source lacks bundled dependency ' + missing[0] + '. Import a complete source ZIP including submodules.')
        return
    if engine.profile != 'traditional':
        return
    supported = _traditional_recipe(root, engine)
    if not supported:
        if update or (current and _traditional_recipe(current, engine)):
            raise ValueError('Traditional source is not qualified for this build adapter; the installed source was retained.')
        return
    dest = traditional._confined(engine, root / 'submodules/websocketpp')
    if dest.exists() and any(dest.iterdir()):
        _verified(engine, dest)
        return
    if current:
        try:
            path, entries = websocket_tree(engine, current)
        except ValueError:
            engine.check_cancel()
        else:
            traditional._copy_tree(engine, path, dest, entries)
            return
    if online:
        with tempfile.TemporaryDirectory(prefix='source-dep-', dir=root.parent) as temporary:
            archive = Path(temporary) / 'websocketpp.tar.gz'
            engine.log('Preparing pinned websocketpp for offline builds')
            traditional._fetch_websocket(engine, archive)
            _expand_dependency(engine, archive, dest)
    elif update:
        raise ValueError('The reviewed source needs pinned websocketpp. Import the dependency in this world or use a complete prepared source ZIP.')


def _origin(marker):
    result = {}
    repo = marker.get('repo', '')
    commit = marker.get('commit', '')
    if isinstance(repo, str) and re.fullmatch(r'https://github\.com/[\w.-]+/[\w.-]+', repo, re.ASCII):
        result['repo'] = repo
    if isinstance(commit, str) and re.fullmatch('[0-9a-f]{40}', commit):
        result['commit'] = commit
    return result


def read_bundle(engine, extracted, root, entries):
    """An offline bundle is an archive. Its advisory origin cannot authorize upstream binaries."""
    path = extracted / MANIFEST
    if not path.exists():
        return None
    if root != extracted / 'source' or path.is_symlink() or path.stat().st_size > 65536:
        raise ValueError('Invalid prepared source ZIP layout')
    data = json.loads(path.read_text())
    if (not isinstance(data, dict) or type(data.get('format')) is not int or data['format'] not in (1, 2)
            or data.get('family') != engine.profile):
        raise ValueError('Choose a prepared source ZIP for the selected server template')
    if data.get('tree_sha256') != updates.identity(entries):
        raise ValueError('Prepared source files differ from the exported inventory')
    if engine.profile == 'traditional':
        _verified(engine, root / 'submodules/websocketpp')
    elif engine.profile == 'custom' and custom_missing(root):
        raise ValueError('Prepared source ZIP is missing bundled build dependencies')
    if data['format'] == 2:
        template_dependencies.read_bundle(engine, data, extracted, root, entries)
    return {'format': data['format'], 'family': engine.profile, 'tree_sha256': data['tree_sha256'], **_origin(data)}


def export_source(engine, args):
    import template_inputs
    template_dependencies.require(engine)
    items = template_dependencies.dependencies(engine)
    root = engine.source_root()
    marker = updates._read(root / 'trasc-source.json')
    entries = updates.inventory(root, engine.check_cancel)
    origins = {name: updates._path(root, name) for name in entries}
    if engine.profile == 'traditional':
        if not _traditional_recipe(root, engine):
            raise ValueError('This Traditional source does not match its build adapter')
        dep, verified = websocket_tree(engine, root)
        for name in [item for item in entries if item.startswith(WS_PREFIX)]:
            del entries[name], origins[name]
        for name, meta in verified.items():
            path = updates._path(dep, name)
            key = WS_PREFIX + name
            entries[key] = dict(meta, executable=bool(path.stat().st_mode & 0o111))
            origins[key] = path
    elif engine.profile == 'takp':
        takp_build.qualify_source(root, engine.check_cancel)
    else:
        missing = custom_missing(root)
        if missing:
            raise ValueError('Source lacks bundled dependency ' + missing[0])
    updates._validated_entries(entries)
    fingerprint = updates.identity(entries)
    source = marker.get('prepared_source') or marker
    manifest = {'format': 1, 'family': engine.profile, 'tree_sha256': fingerprint, **_origin(source)}
    if items:
        manifest.update(format=2, dependencies=template_dependencies.contract(items))
    if engine.profile == 'takp':
        manifest.update(repo=takp_build.REPOSITORY, commit=takp_build.REVISION)
    # The same source tree can be distributed with different original ZIP bytes.
    export_identity = updates.identity(manifest) if items else fingerprint
    dest = engine.work / 'exports' / ('prepared-source-' + engine.profile + '-' + export_identity[:16] + '.zip')
    temp = dest.with_suffix('.' + secrets.token_hex(6) + '.part')
    try:
        with zipfile.ZipFile(temp, 'x', compression=zipfile.ZIP_DEFLATED, compresslevel=3) as bundle:
            bundle.writestr(MANIFEST, json.dumps(manifest))
            for digest, item in {item['sha256']:item for item in items}.items():
                archive = template_inputs.cached(engine, item)
                if archive is None:
                    raise ValueError('The dependency archive changed during export: ' + item['label'])
                info = zipfile.ZipInfo('template-dependencies/' + digest + '.zip')
                received = hashlib.sha256()
                with archive.open('rb') as stream, bundle.open(info, 'w', force_zip64=True) as output:
                    while block := stream.read(1024 * 1024):
                        engine.check_cancel()
                        received.update(block)
                        output.write(block)
                if received.hexdigest() != digest:
                    raise ValueError('The dependency archive changed during export: ' + item['label'])
            if (root / 'zone').is_dir():
                bundle.writestr('source/zone/', b'')
            for name, path in sorted(origins.items()):
                info = zipfile.ZipInfo('source/' + name)
                info.create_system = 3
                info.external_attr = (0o100755 if entries[name]['executable'] else 0o100644) << 16
                info.compress_type = zipfile.ZIP_DEFLATED
                digest = hashlib.sha256()
                with path.open('rb') as stream, bundle.open(info, 'w', force_zip64=True) as output:
                    while True:
                        engine.check_cancel()
                        block = stream.read(1024 * 1024)
                        if not block:
                            break
                        output.write(block)
                        digest.update(block)
                if digest.hexdigest() != entries[name]['sha256']:
                    raise ValueError('Source changed during export. Retry the export.')
        engine.check_cancel()
        os.replace(temp, dest)
        return {'file': str(dest.relative_to(engine.work)), 'tree_sha256': fingerprint,
                'revision': manifest.get('commit', fingerprint)}
    finally:
        temp.unlink(missing_ok=True)


def _finish_import(engine, journal):
    """Complete a committed rotation or restore the exact previous current tree."""
    sources = journal.parent
    current, previous = sources / 'current', sources / 'previous'
    old = journal / 'old-current'
    plan = updates._read(journal / 'plan.json')
    if (plan.get('family') != engine.profile or type(plan.get('had_current')) is not bool
            or type(plan.get('had_ledger')) is not bool or plan.get('phase') not in ('applying', 'committed')):
        raise ValueError('Cannot recognize interrupted source import; preserve the source folders for recovery')
    if plan['phase'] == 'committed':
        if old.exists():
            if previous.exists():
                os.replace(previous, journal / 'obsolete')
            os.replace(old, previous)
        marker = updates._source_marker(updates._read(current / 'trasc-source.json'))
        if marker.get('type') == 'github':
            engine.config.update(repo=marker['repo'], ref=marker['ref'])
            engine.save()
    else:
        if old.exists() or not plan['had_current']:
            if current.exists():
                os.replace(current, journal / 'uncommitted')
            if old.exists():
                os.replace(old, current)
        ledger = sources / 'managed-source.json'
        if plan['had_ledger']:
            updates._atomic(ledger, updates._read(journal / 'old-ledger.json'))
        else:
            ledger.unlink(missing_ok=True)
    updates._fsync_parent(sources)
    # Drop the recovery marker atomically. A cleanup interruption is harmless.
    discarded = sources / ('import-discard-' + secrets.token_hex(6))
    os.replace(journal, discarded)
    updates._fsync_parent(sources)
    shutil.rmtree(discarded, ignore_errors=True)


def recover_import(engine):
    journal = traditional._confined(engine, engine.work / 'sources/.import-transaction')
    if journal.exists():
        _finish_import(engine, journal)


def activate_source(engine, stage, candidate, metadata, entries):
    """Journal replacement before moving an existing world source or its update ledger."""
    sources = engine.work / 'sources'
    current, ledger = sources / 'current', sources / 'managed-source.json'
    journal = sources / '.import-transaction'
    recover_import(engine)
    new_journal = stage.parent / ('import-preparing-' + secrets.token_hex(6))
    new_journal.mkdir()
    try:
        plan = {'family': engine.profile, 'phase':'applying', 'had_current': current.exists(),
                'had_ledger': ledger.exists()}
        if ledger.exists():
            updates._atomic(new_journal / 'old-ledger.json', updates._read(ledger))
        updates._atomic(new_journal / 'plan.json', plan)
        engine.check_cancel()
        os.replace(new_journal, journal)
        updates._fsync_parent(sources)
    finally:
        shutil.rmtree(new_journal, ignore_errors=True)
    try:
        if current.exists():
            os.replace(current, journal / 'old-current')
            updates._fsync_parent(journal)
        os.replace(candidate, current)
        updates._fsync_parent(sources)
        updates._atomic(ledger, {'format': updates.FORMAT, 'profile': engine.profile,
                                 'source':metadata, 'entries':entries, 'tree_sha256':updates.identity(entries)})
        updates._atomic(journal / 'plan.json', dict(plan, phase='committed'))
    except BaseException:
        _finish_import(engine, journal)
        raise
    _finish_import(engine, journal)
