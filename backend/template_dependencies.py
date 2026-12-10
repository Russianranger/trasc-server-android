"""Install SHA-pinned template ZIPs as source inputs for named EQEmu worlds."""
import contextlib
import hashlib
import os
from pathlib import Path
import stat
import tempfile
import zipfile

import source_updates as updates

MAX_ENTRIES = 20000
MAX_EXPANDED = 256 * 1024**2


def dependencies(engine):
    import template_inputs
    return [item for item in template_inputs.declarations(engine)['files'] if item['kind'] == 'dependency']


def contract(items):
    # Identical build inputs can be shared even if another maintainer chose a
    # different label, mirror or filename for exactly the same library.
    return sorted([dict(target=item['target'], sha256=item['sha256'], stripRoot=item.get('stripRoot', ''))
                   for item in items], key=lambda entry: entry['target'])


def _target(root, item):
    server = root / 'Release-NMS-Server' if (root / 'Release-NMS-Server/CMakeLists.txt').is_file() else root
    return updates._path(server, item['target'])


def _contents(engine, archive, item, directory=None):
    """Read the pinned library and optionally populate an empty staging tree."""
    if archive.stat().st_size > MAX_EXPANDED + 4 * 1024**2:
        raise ValueError('Dependency ZIP exceeds the compressed size limit')
    wrapper = item.get('stripRoot', '')
    entries = {}
    names = set()
    total = 0
    try:
        with zipfile.ZipFile(archive) as z:
            if len(z.infolist()) > MAX_ENTRIES:
                raise ValueError('Dependency ZIP has too many members')
            for member in z.infolist():
                engine.check_cancel()
                name = member.filename.removesuffix('/')
                updates._name(name)
                mode = member.external_attr >> 16
                if (member.orig_filename != member.filename or member.flag_bits & 1 or
                        stat.S_IFMT(mode) not in (0, stat.S_IFDIR if member.is_dir() else stat.S_IFREG)):
                    raise ValueError('Dependency ZIP must contain ordinary files and folders')
                if name in names or name.split('/')[-1] == 'trasc-source.json':
                    raise ValueError('Unexpected or duplicate dependency ZIP member: ' + name)
                names.add(name)
                if wrapper:
                    if name == wrapper and member.is_dir():
                        continue
                    if not name.startswith(wrapper + '/'):
                        raise ValueError('Dependency ZIP must contain the declared wrapper folder ' + wrapper)
                    name = name[len(wrapper)+1:]
                if member.is_dir():
                    continue
                total += member.file_size
                if total > MAX_EXPANDED or member.file_size > updates.MAX_FILE:
                    raise ValueError('Dependency ZIP exceeds its expanded size limit')
                digest = hashlib.sha256()
                written = 0
                target = None
                if directory is not None:
                    target = updates._path(directory, name)
                    target.parent.mkdir(parents=True, exist_ok=True)
                with z.open(member) as src:
                    with target.open('xb') if target else contextlib.nullcontext() as out:
                        while data := src.read(1024**2):
                            engine.check_cancel()
                            written += len(data)
                            if written > member.file_size:
                                raise ValueError('Dependency ZIP member size changed')
                            if target:
                                out.write(data)
                            digest.update(data)
                        if written != member.file_size:
                            raise ValueError('Incomplete dependency ZIP member')
                if target:
                    target.chmod(0o755 if mode & 0o111 else 0o644)
                entries[name] = dict(bytes=written, sha256=digest.hexdigest(), executable=bool(mode & 0o111))
    except (zipfile.BadZipFile, NotImplementedError) as error:
        raise ValueError('Invalid dependency ZIP: ' + str(error)) from error
    if not entries:
        raise ValueError('Dependency ZIP contains no source files')
    for name in entries:
        if any(parent.as_posix() in entries for parent in Path(name).parents):
            raise ValueError('A dependency ZIP file is also used as a folder')
    return entries


def _expected(engine, archive, item):
    # cached()/store() validate the ZIP digest before this function is used.
    # Installed file contents are rechecked separately, including on each build.
    key = (item['sha256'], item.get('stripRoot', ''))
    cache = getattr(engine, '_template_zip_inventories', None)
    if cache is None:
        cache = engine._template_zip_inventories = {}
    if key not in cache:
        if len(cache) >= 32:
            cache.clear()
        cache[key] = _contents(engine, archive, item)
    return cache[key]


def _matches(engine, target, expected):
    return target.is_dir() and any(target.iterdir()) and updates.inventory(target, engine.check_cancel, managed_source=False) == expected


def installed(engine, item):
    import template_inputs
    archive = template_inputs.cached(engine, item)
    if archive is None:
        return False
    try:
        target = _target(engine.source_root(), item)
        return bool(_matches(engine, target, _expected(engine, archive, item)))
    except (OSError, ValueError):
        engine.check_cancel()
        return False


def missing(engine):
    return [item for item in dependencies(engine) if not installed(engine, item)]


def require(engine):
    missing_inputs = missing(engine)
    if missing_inputs:
        raise ValueError('Open Setup → Template requirements and apply the pinned build dependency: ' +
                         missing_inputs[0]['label'])


def _install(engine, root, item, archive):
    target = _target(root, item)
    expected = _expected(engine, archive, item)
    if target.exists() and (not target.is_dir() or any(target.iterdir())):
        if not _matches(engine, target, expected):
            raise ValueError('The source contains different files at ' + item['target'] +
                             '. Review the source and the template dependency before applying it.')
        return target, expected
    updates._mkdir_durable(target.parent)
    # Stage outside the live source so a process interruption cannot leave partial
    # files in its build inputs. Both locations are on the world's filesystem.
    with tempfile.TemporaryDirectory(prefix='dependency-', dir=engine.work/'sources') as temporary:
        stage = Path(temporary) / 'input'
        stage.mkdir()
        if _contents(engine, archive, item, stage) != expected:
            raise ValueError('Dependency ZIP changed during installation')
        engine.check_cancel()
        os.replace(stage, target)
        updates._fsync_parent(target.parent)
    return target, expected


def apply(engine, item, path):
    if engine.server_running():
        raise ValueError('Stop the server before applying a build dependency.')
    updates.recover(engine)
    root = engine.source_root()
    ledger = engine.work / 'sources/managed-source.json'
    current = None
    if ledger.exists():
        current = updates._read(ledger)
        entries = updates._validated_entries(current['entries'])
        if (current.get('profile') != engine.profile or current.get('source') != updates._read(root/'trasc-source.json')
                or current.get('tree_sha256') != updates.identity(entries)):
            raise ValueError('Source receipt changed. Reimport the original source before continuing.')
    target, expected = _install(engine, root, item, path)
    # Authorize only the newly verified bytes in the update ledger. A retry
    # repairs this ledger if the process stopped after installing the tree.
    if current is not None:
        prefix = target.relative_to(root).as_posix() + '/'
        entries.update({prefix + name: value for name, value in expected.items()})
        current['tree_sha256'] = updates.identity(entries)
        updates._atomic(ledger, current)
    return {'message': 'Verified and installed ' + item['label'] + ' into ' + item['target'] + '.'}


def recover_new_inputs(engine, root, actual, expected):
    """Recover the narrow interval between installing a library and saving its receipt."""
    import template_inputs
    for item in dependencies(engine):
        prefix = _target(root, item).relative_to(root).as_posix() + '/'
        if any(name.startswith(prefix) for name in expected):
            continue  # A previous managed input must still go through normal conflict checks.
        files = {name[len(prefix):]:entry for name, entry in actual.items() if name.startswith(prefix)}
        archive = template_inputs.cached(engine, item)
        if files and archive and files == _expected(engine, archive, item):
            expected.update({prefix + name:entry for name, entry in files.items()})
    return expected


def prepare_candidate(engine, root, *, update):
    """Hydrate imported/reviewed source with this world's already acquired inputs."""
    import template_inputs
    for item in dependencies(engine):
        archive = template_inputs.cached(engine, item)
        if archive:
            _install(engine, root, item, archive)
        elif update:
            raise ValueError('Acquire the template build dependency before updating the source: ' + item['label'])


def read_bundle(engine, data, extracted, root, entries):
    import template_inputs
    items = dependencies(engine)
    if not items or data.get('dependencies') != contract(items):
        raise ValueError('This prepared source ZIP needs a world template with matching build dependencies.')
    # Validate every source subtree and archive before adding any payload to this
    # world's cache. Bytes from the package never change the world's declarations.
    archives = {}
    for item in items:
        path = updates._path(extracted, 'template-dependencies/' + item['sha256'] + '.zip')
        if not path.is_file() or updates._digest(path, engine.check_cancel) != item['sha256']:
            raise ValueError('Prepared source is missing the exact dependency archive: ' + item['label'])
        prefix = _target(root, item).relative_to(root).as_posix() + '/'
        actual = {name[len(prefix):]:meta for name, meta in entries.items() if name.startswith(prefix)}
        if actual != _expected(engine, path, item):
            raise ValueError('Prepared source contains different files for ' + item['label'])
        archives[item['sha256']] = (item, path)
    for item, path in archives.values():
        template_inputs.store(engine, item, path)
