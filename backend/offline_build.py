"""Read-only checks for rebuilding the selected world's source without downloads."""
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile

import offline_sources
import source_updates
import takp_build
import template_dependencies
import traditional_build

# The compiler consumes these server directories. Database dumps, maps and
# quests can be changed independently of the build. Stock source signatures
# are generated from git ls-tree -rz for the released revisions.
COMPILED = {'cmake', 'common', 'client_files', 'libs', 'submodules', 'eqlaunch', 'hc', 'loginserver',
            'queryserv', 'shared_memory', 'ucs', 'world', 'zone', 'dependencies', 'tests', 'utils'}
KNOWN_INPUTS = {
    'custom': 'f0a2508a150a7e5a1720460e7adcd78b5b0d76c863710e6c55da812c10488d24',
    'traditional': 'fac993388af5b5cd66347f8761412f6de188faa4eb03f030370d8e30c41c0a75',
}

# Exact pristine and adapted Triptych builds, including older offline restores.
UPDATE_WORLD_INPUTS = frozenset({
    # b527d055
    'b8a2a3b212e3310a26e29ba64d54d55bf38237519ac639104419e2b852b2a6bd',
    'f8d4b3156d4c52eb063f89b6a50b66881468a306ee2d8fcd9cb98f51c2e6c2cd',
    # 715176a9
    '28865dae816a3c3ba87b02d1d7b5cc9f41f9d4b1a8cdc881a423d29a03779cb8',
    'ea0ee0b9cf3bdfa4acc9d2d95a724a7e71a51b2f9ea221fc6ff1e043596423f3',
    # ae16ef07
    '4deb052f3e7c071c493315de4bf869fa13619db2deda79802969fc53f9957f80',
    '3158dbe6bf447eb64fa60ba5e12929538bab5c3ccbb9cca87507bf4741daaf54',
})


def _skip(family, path):
    return family == 'traditional' and path in ('submodules/vcpkg', 'submodules/websocketpp')


def known_build_inputs(family, source, check=lambda: None):
    """Fingerprint local bytes even for a ZIP reporting a familiar revision."""
    source = Path(source)
    entries = []
    total = 0
    for directory, dirs, files in os.walk(source):
        relative = Path(directory).relative_to(source)
        dirs[:] = [name for name in dirs if name != '.git'
                   and (relative.parts or name in COMPILED)
                   and not _skip(family, (relative / name).as_posix())]
        for name in dirs:
            if (Path(directory) / name).is_symlink():
                raise ValueError('Source contains a symbolic link: ' + str(relative / name))
        for name in files:
            if not relative.parts and name != 'CMakeLists.txt' and not name.endswith('.cmake'):
                continue
            check()
            path = Path(directory) / name
            info = path.lstat()
            if not stat.S_ISREG(info.st_mode) or info.st_size > source_updates.MAX_FILE:
                raise ValueError('Invalid build input: ' + str(relative / name))
            total += info.st_size
            if total > source_updates.MAX_BYTES or len(entries) >= source_updates.MAX_FILES:
                raise ValueError('Server source exceeds its build inspection limit')
            digest = hashlib.sha1(b'blob ' + str(info.st_size).encode() + b'\0', usedforsecurity=False)
            with path.open('rb') as stream:
                while data := stream.read(1024 * 1024):
                    check()
                    digest.update(data)
            entries.append(((relative / name).as_posix().encode(), digest.digest()))
    tree = hashlib.sha256()
    for entry, blob in sorted(entries):
        tree.update(entry + b'\0' + blob)
    digest = tree.hexdigest()
    return digest == KNOWN_INPUTS[family] or (family == 'custom' and digest in UPDATE_WORLD_INPUTS)


def _runtime(engine):
    if engine.profile == 'custom':
        marker = json.loads(traditional_build.RUNTIME_MARKER.read_bytes())
        if marker.get('architecture') != 'arm64' or marker.get('profile', 'custom') != 'custom':
            raise ValueError('Open the Triptych ARM64 runtime')
        if not all(Path(path).is_file() for path in ('/usr/bin/ninja', '/usr/bin/g++', '/usr/lib/aarch64-linux-gnu/liblua5.1.so')):
            raise ValueError('The Triptych compiler runtime is incomplete')
        return source_updates.custom_runtime_identity(engine)
    environment = (takp_build.runtime(engine) if engine.profile == 'takp' else traditional_build._runtime(engine))
    if not environment['ready']:
        raise ValueError(environment['message'])
    return environment['identity']


def _guard_probe(engine):
    if not getattr(engine, '_offline_guard_verified', False):
        result = subprocess.run([sys.executable, '-I', str(Path(__file__).with_name('offline_exec.py')), '--probe'],
                                stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=10)
        if result.returncode:
            raise ValueError(result.stderr.strip() or 'The compiler runtime could not enforce offline builds')
        engine._offline_guard_verified = True


def clean_build(engine, args):
    if engine.server_running():
        raise ValueError('Stop the server before verifying an offline build')
    if engine.profile == 'takp':
        raise ValueError('The TAKP template already verifies its complete sealed source. Choose Build imported source.')
    # This is an independent configure + compile. No existing Ninja cache
    # is removed or adopted, and the source/build provenance stays the same.
    source_updates.recover(engine)
    with tempfile.TemporaryDirectory(prefix='offline-verify-', dir=engine.work / 'builds') as staging:
        engine._offline_verify_root = Path(staging)
        try:
            return engine.build({'jobs': args.get('jobs', 1)})
        finally:
            del engine._offline_verify_root


def record_cold_build(engine):
    # The normal stage verifier already rechecked the input, runtime and output
    # identities after compilation. Store only those identities from its receipt.
    if engine.profile == 'takp':
        return  # The pinned full-tree check already qualifies this family.
    info = source_updates._read(engine.work / 'server/bin.staged/build-info.json')
    source = info['input_sha256'] if engine.profile == 'traditional' else info['source_tree_sha256']
    source_updates._atomic(engine.work / 'builds/offline-build-proof.json', {
        'format': 1, 'source': source, 'runtime': info['runtime_identity']})


def status(engine):
    state = dict(profile=engine.profile, revision='', ready=False, can_build=False,
                 status='no_source', message='Import the server source for this world.', missing=[], actions=['import_source'])
    try:
        source = engine.source_root()
        marker = source_updates._read(source / 'trasc-source.json')
        origin = marker.get('prepared_source') if isinstance(marker.get('prepared_source'), dict) else {}
        state['revision'] = marker.get('commit') or origin.get('commit') or marker.get('archive_sha256') or origin.get('tree_sha256') or 'Local source'
    except (OSError, ValueError):
        return state
    try:
        runtime = _runtime(engine)
        _guard_probe(engine)
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        return dict(state, status='runtime_missing', message=str(error), actions=['install_runtime', 'check'])
    try:
        missing_inputs = template_dependencies.missing(engine)
        if missing_inputs:
            labels = [item['label'] for item in missing_inputs]
            return dict(state, status='dependency_missing', missing=labels,
                        message='Open Setup → Template requirements and apply ' + labels[0] + '.',
                        actions=['template_requirements', 'check'])
        if engine.profile == 'takp':
            takp_build.qualify_source(source, engine.check_cancel)
            known = True
        elif engine.profile == 'traditional':
            traditional_build._guard_source(engine)
            try:
                offline_sources.websocket_tree(engine, source)
            except (ValueError, OSError) as error:
                engine.check_cancel()
                return dict(state, status='dependency_missing', missing=['websocketpp'],
                            message=f'Prepare the pinned websocketpp dependency. {error}',
                            actions=['import_websocketpp', 'prepare_online', 'check'])
            known = known_build_inputs(engine.profile, source, engine.check_cancel)
        else:
            server = source / 'Release-NMS-Server' if (source / 'Release-NMS-Server').is_dir() else source
            missing = offline_sources.custom_missing(source, marker)
            if missing:
                return dict(state, status='dependency_missing', missing=missing, message='Supply the missing bundled dependency: ' + missing[0],
                            actions=['import_source', 'check'])
            known = known_build_inputs(engine.profile, server, engine.check_cancel)
        if not known:
            proof = engine.work / 'builds' / 'offline-build-proof.json'
            if proof.is_file():
                receipt = source_updates._read(proof)
                if receipt.get('format') == 1 and receipt.get('runtime') == runtime:
                    current = (traditional_build._source_sha_cached(engine, source) if engine.profile == 'traditional'
                               else source_updates.source_identity_cached(engine))
                    known = receipt.get('source') == current
        if known:
            return dict(state, ready=True, can_build=True, status='ready', message='Ready to build offline.', actions=['build'])
        return dict(state, status='unverified', can_build=True, actions=['offline_verify_build', 'check'],
                    message='This source differs from the qualified build inputs. A clean offline build can verify it.')
    except (OSError, ValueError, KeyError, TypeError) as error:
        engine.check_cancel()
        return dict(state, status='invalid', message=str(error), actions=['import_source', 'check'])
