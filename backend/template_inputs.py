"""Acquire named-world template inputs; only explicit Apply changes the installed world."""
import contextlib
import hashlib
import http.client
import ipaddress
import json
import os
from pathlib import Path
import re
import shutil
import socket
import ssl
import stat
import tempfile
import unicodedata
from urllib.parse import urljoin, urlsplit

import client_identity
import content_baseline
import custom_deployment
import takp_runtime
import traditional_content

EMPTY = {'files': [], 'client_builds': []}
KINDS = {'custom': {'database', 'maps', 'quests', 'dependency'},
         'traditional': {'database', 'maps', 'quests', 'assets', 'dependency'}, 'takp': {'maps', 'quests'}}
EXTENSIONS = ('.zip', '.tar', '.tar.gz', '.tgz', '.tar.bz2', '.tbz2', '.tar.xz', '.txz')
SHA = re.compile(r'[0-9a-f]{64}')
SEGMENT = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,79}')
MAX_BYTES = custom_deployment.MAX_FILE


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _label(s):
    return (isinstance(s, str) and 0 < len(s) <= 80 and s == s.strip()
            and all(unicodedata.category(ch) not in {'Cc', 'Cf', 'Cs', 'Zl', 'Zp'} for ch in s))


def _parts(url):
    _require(isinstance(url, str) and len(url) <= 2048 and url.isascii()
             and all(32 < ord(c) < 127 for c in url) and '\\' not in url, 'Invalid template download URL')
    p = urlsplit(url)
    host = p.hostname or ''
    _require(url.startswith('https://') and p.scheme == 'https' and p.username is None and p.password is None and '#' not in url
             and p.port in (None, 443) and '.' in host and len(host) <= 253
             and all(re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?', part) for part in host.split('.'))
             and not host.endswith(('.local', '.localhost', '.internal', '.home.arpa')) and host != 'home.arpa'
             and host.split('.')[-1][0].isalpha(), 'Template downloads require a public HTTPS hostname')
    return p


def read(engine, path):
    if path is None:
        return EMPTY
    declared = engine.work / 'run/template-requirements.json'
    _require(engine.instance in ('world1','world2','world3') and Path(path) == declared,
             'Requirements must belong to the selected named world')
    file = custom_deployment.confined(engine, declared)
    _require(file.is_file() and file.stat().st_size <= 192 * 1024, 'Invalid world requirements file')
    data = json.loads(file.read_bytes())
    _require(isinstance(data, dict) and not (data.keys() - EMPTY.keys()), 'Unknown world requirement')
    result = {k:data.get(k, []) for k in EMPTY}
    files, clients = result['files'], result['client_builds']
    _require(isinstance(files, list) and len(files) <= 32 and isinstance(clients, list) and len(clients) <= 16,
             'Too many template requirements')
    ids, kinds, targets, fingerprints = set(), set(), [], set()
    for f in files:
        _require(isinstance(f, dict) and not (f.keys() - {'id','kind','label','filename','sha256','url','target','stripRoot'}),
                 'Unknown template file field')
        ident, kind, name = (f.get(k) for k in ('id','kind','filename'))
        _require(isinstance(ident,str) and re.fullmatch(r'[a-z][a-z0-9_-]{0,47}', ident) and ident not in ids,
                 'Invalid or duplicate template input ID')
        ids.add(ident)
        _require(isinstance(kind,str) and kind in KINDS[engine.profile] and (kind == 'dependency' or kind not in kinds),
                 'Repeated or unsupported template input for this server family')
        kinds.add(kind)
        _require(_label(f.get('label')) and isinstance(f.get('sha256'), str) and SHA.fullmatch(f['sha256']),
                 'Each template input needs a label and SHA-256 checksum')
        _require(isinstance(name,str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_. -]{0,159}',name)
                 and not name.endswith((' ', '.')) and not re.match(r'(?i)^(?:con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\.|$)',name),
                 'Use an ordinary template filename')
        extensions = ('.zip',) if kind == 'dependency' else ('.sql','.sql.gz','.zip') if kind == 'database' else EXTENSIONS
        _require(name.lower().endswith(extensions), 'Invalid file extension for template ' + kind)
        if 'url' in f:
            _parts(f['url'])
        if kind == 'dependency':
            target = f.get('target')
            _require(isinstance(target,str) and len(target) <= 240, 'Invalid dependency target')
            parts = target.split('/')
            _require(len(parts) >= 2 and parts[0] in ('submodules','libs') and all(SEGMENT.fullmatch(p) for p in parts),
                     'Dependency target must be inside submodules or libs')
            _require(not any(target == t or target.startswith(t+'/') or t.startswith(target+'/') for t in targets),
                     'Dependency destinations overlap')
            if engine.profile == 'traditional':
                _require(not any(target == reserved or target.startswith(reserved + '/')
                                 for reserved in ('submodules/vcpkg', 'submodules/websocketpp')),
                         'Traditional manages this dependency destination')
            targets.append(target)
            if 'stripRoot' in f:
                _require(isinstance(f['stripRoot'],str) and SEGMENT.fullmatch(f['stripRoot']), 'Invalid dependency wrapper')
        else:
            _require(not {'target','stripRoot'}.intersection(f), 'Only dependencies can declare source destinations')
    for c in clients:
        _require(isinstance(c,dict) and set(c) == {'label','sha256'} and _label(c['label'])
                 and isinstance(c['sha256'],str) and SHA.fullmatch(c['sha256']) and c['sha256'] not in fingerprints,
                 'Invalid or duplicate template client build')
        fingerprints.add(c['sha256'])
    return result


def declarations(engine):
    return getattr(engine, 'template_requirements', EMPTY)


def _cache(engine, item):
    if item['kind'] == 'database':
        return custom_deployment.confined(engine, engine.work/'incoming/.template-database'/item['sha256']/item['filename'])
    return custom_deployment.confined(engine, engine.work/'template-inputs/cache'/item['sha256'])


def _identity(info):
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def cached(engine, item):
    path = _cache(engine, item)
    if not path.exists():
        return None
    info = path.stat()
    _require(stat.S_ISREG(info.st_mode) and info.st_size <= MAX_BYTES, 'Invalid cached template input')
    key = _identity(info)
    memo = getattr(engine, '_template_digests', None)
    if memo is None:
        engine._template_digests = memo = {}
    record = memo.get(item['sha256'])
    if not record or record[0] != key:
        actual = custom_deployment.digest(path, engine.check_cancel)
        _require(_identity(path.stat()) == key, 'Cached input changed during verification')
        memo[item['sha256']] = (key, actual)
    return path if memo[item['sha256']][1] == item['sha256'] else None


def _save_stream(engine, item, stream, size=None):
    path = _cache(engine, item)
    custom_deployment._mkdir(engine, path.parent)
    free = shutil.disk_usage(path.parent).free - 64 * 1024**2
    limit = min(MAX_BYTES, free)
    _require(size is None or 0 <= size <= limit, 'Not enough storage for this template input or file is too large')
    digest = hashlib.sha256()
    total = 0
    with tempfile.NamedTemporaryFile(prefix='.receive-', dir=path.parent, delete=False) as handle:
        tmp = Path(handle.name)
        try:
            while True:
                engine.check_cancel()
                block = stream.read(1024**2)
                if not block:
                    break
                total += len(block)
                _require(total <= limit, 'Template input exceeds available space or archive size limit')
                handle.write(block)
                digest.update(block)
            _require(size is None or total == size,'Incomplete template input')
            _require(digest.hexdigest() == item['sha256'], 'SHA-256 mismatch for ' + item['filename'] + '. Choose the declared revision.')
            handle.flush()
            os.fsync(handle.fileno())
            engine.check_cancel()
            os.replace(tmp, path)
            custom_deployment._fsync(path.parent)
            engine._template_digests = getattr(engine, '_template_digests', {})
            engine._template_digests[item['sha256']] = (_identity(path.stat()), item['sha256'])
        finally:
            tmp.unlink(missing_ok=True)
    return path


def store(engine,item,path):
    path = Path(path)
    _require(not path.is_symlink() and path.is_file(), 'Choose an ordinary template input file')
    with path.open('rb') as source:
        return _save_stream(engine, item, source, os.fstat(source.fileno()).st_size)


@contextlib.contextmanager
def _response(url):
    # Connect to the exact address we validated and authenticate the original
    # DNS hostname with TLS. Recheck each redirect, including CDN redirects.
    for _ in range(6):
        parts = _parts(url)
        host = parts.hostname
        addresses = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
        _require(addresses and all(ipaddress.ip_address(a[4][0]).is_global and not ipaddress.ip_address(a[4][0]).is_multicast
                                   for a in addresses), 'Template downloads must use a public network address')
        conn = http.client.HTTPSConnection(host, timeout=60)
        try:
            for index, (family, socktype, proto, _, addr) in enumerate(addresses):
                raw = socket.socket(family, socktype, proto)
                try:
                    raw.settimeout(60)
                    raw.connect(addr)
                    conn.sock = ssl.create_default_context().wrap_socket(raw, server_hostname=host)
                    break
                except OSError:
                    raw.close()
                    if index == len(addresses) - 1:
                        raise
            resource = parts.path or '/'
            if parts.query:
                resource += '?' + parts.query
            conn.request('GET', resource, headers={'User-Agent':'curl/8.10.1', 'Accept':'*/*', 'Accept-Encoding':'identity'})
            with conn.getresponse() as response:
                if response.status in (301,302,303,307,308):
                    loc = response.getheader('Location')
                    _require(loc, 'Template download redirect has no address')
                    url = urljoin(url, loc)
                    continue
                _require(response.status == 200, 'Template download returned HTTP ' + str(response.status))
                yield response
                return
        finally:
            conn.close()
    raise ValueError('Too many template download redirects')


def _database_choices(engine, file, path):
    candidates = engine.database_catalog(only=path)
    bundles = [c for c in candidates if c['kind'] in ('peq_bundle', 'unsupported_bundle')]
    if bundles:
        _require(len(bundles) == 1 and bundles[0]['kind'] == 'peq_bundle' and engine.profile == 'traditional',
                 'This archive needs one complete Traditional PEQ seed bundle')
        return [{'id':bundles[0]['id'], 'label':bundles[0]['label']}]
    _require(0 < len(candidates) <= 64, 'Choose a database archive with an identifiable SQL seed')
    return [{'id':c['id'], 'label':c['id'].partition('!')[2] or file['filename']} for c in candidates]


def _destination(engine, kind):
    relative = 'maps' if kind == 'maps' else 'server/' + kind
    return custom_deployment.confined(engine, engine.work/relative)


def _installed(engine, item):
    kind = item['kind']
    if kind == 'dependency':
        import template_dependencies
        return template_dependencies.installed(engine, item)
    if kind == 'database':
        source = engine.config.get('database_source', '').partition('!')[0]
        return bool(engine.config.get('database_imported')) and source == _cache(engine,item).relative_to(engine.work).as_posix()
    folder = _destination(engine, kind)
    marker = (takp_runtime.MARKER if engine.profile == 'takp' else
              content_baseline.MAPS_MARKER if kind == 'maps' else traditional_content.MARKER)
    marker = custom_deployment.confined(engine, folder/marker)
    if not marker.is_file():
        return False
    _require(marker.stat().st_size <= 1024**2, 'Invalid installed content receipt')
    data = json.loads(marker.read_bytes())
    return (isinstance(data,dict) and data.get('profile') == engine.profile and data.get('kind') == kind
            and data.get('archive_sha256') == item['sha256'])


def _replace_required(engine, kind):
    if kind == 'dependency':
        return False  # The source adapter refuses to replace a conflicting source tree.
    if kind == 'database':
        return bool(engine.config.get('database_imported'))
    folder = _destination(engine, kind)
    return folder.exists() and (kind != 'maps' or any(folder.iterdir()))


def _client_evidence(engine):
    root = engine.work/'client/current'
    receipt = custom_deployment.confined(engine, root/'trasc-client.json')
    if not receipt.is_file():
        return client_identity.inspect(engine)
    record = client_identity._receipt(engine, receipt)
    name = record.get('executable', 'eqgame.exe')
    if not isinstance(name,str) or name.casefold() not in ('eqgame.exe','hailstone.exe','hailstone'):
        raise ValueError('The client import receipt has an invalid executable. Import the selected client again.')
    executable = custom_deployment.confined(engine, root/name)
    if not executable.is_file():
        return client_identity.inspect(engine)
    evidence = (_identity(receipt.stat()), _identity(executable.stat()))
    last = getattr(engine, '_template_client_evidence', None)
    if last and last[0] == evidence:
        return last[1]
    result = client_identity.inspect(engine)
    engine.check_cancel()
    if result.get('fingerprint'):
        _require(evidence == (_identity(receipt.stat()), _identity(executable.stat())),
                 'The client changed while checking its fingerprint. Check the template again.')
        engine._template_client_evidence = (evidence, result)
    return result


def client_status(engine, builds):
    result = {'builds':builds, 'fingerprint':'', 'state':'unspecified', 'message':'Any build supported by the selected client adapter.'}
    if not builds:
        return result
    try:
        identity = _client_evidence(engine)
        engine.check_cancel()
    except (OSError, ValueError, TypeError) as error:
        engine.check_cancel()
        return dict(result, state='unknown', message=str(error))
    digest = identity.get('fingerprint', '')
    if not digest:
        state = 'missing' if identity['verification'] == 'missing' else 'unknown'
        return dict(result, state=state, message=identity['message'])
    known = next((b for b in builds if b['sha256'] == digest), None)
    if not known:
        return dict(result, state='mismatch', fingerprint=digest, message='The installed executable differs from all declared client builds.')
    return dict(result, state='matched', label=known['label'], fingerprint=digest, message='The installed executable matches ' + known['label'] + '.')


def _row(engine, item):
    row = dict(item, state='missing', cached=False, replace_required=False)
    try:
        source = cached(engine,item)
        row['cached'] = source is not None
        if _installed(engine, item):
            row['state'] = 'applied'
        elif source:
            row['state'] = 'available'
        row['replace_required'] = _replace_required(engine,item['kind']) and row['state'] != 'applied'
        if source and item['kind'] == 'database':
            row['database_choices'] = _database_choices(engine,item,source)
        if not source and _cache(engine,item).exists():
            row['message'] = 'Cached file failed its SHA-256 check. Import or download another copy.'
    except (OSError, ValueError) as error:
        engine.check_cancel()
        row['message'] = str(error)
    return row


def status(engine):
    data = declarations(engine)
    return {'profile':engine.instance, 'family':engine.profile,
            'inputs':[_row(engine, f) for f in data['files']], 'client':client_status(engine,data['client_builds'])}


@contextlib.contextmanager
def _incoming(engine, source):
    incoming = custom_deployment.confined(engine, engine.work/'incoming')
    with tempfile.TemporaryDirectory(prefix='template-', dir=engine.work/'run') as folder:
        # Reserve a distinct flat basename for importers expecting the Android picker layout.
        name = Path(folder).name + '.archive'
        link = custom_deployment.confined(engine, incoming/name)
        try:
            os.link(source, link)
        except FileExistsError:
            raise ValueError('Template import filename is already occupied; retry')
        except OSError:
            with source.open('rb') as inp, link.open('xb') as out:
                try:
                    for block in iter(lambda: inp.read(1024**2), b''):
                        engine.check_cancel()
                        out.write(block)
                except BaseException:
                    link.unlink(missing_ok=True)
                    raise
        try:
            yield name
        finally:
            link.unlink(missing_ok=True)


def _apply(engine, item, args):
    import setup_workflow
    _require(args.get('confirm') is True, 'Confirm applying this template input')
    _require(not engine.server_running(), 'Stop the server before applying template inputs')
    if _installed(engine,item):
        return
    source = cached(engine,item)
    _require(source is not None, 'Acquire the verified template file first')
    kind = item['kind']
    _require(not _replace_required(engine,kind) or args.get('replace') is True,
             'Existing ' + kind + ' data needs explicit replacement confirmation')
    op = {'database':'import_database','maps':'import_maps','dependency':'import_source'}.get(kind,'import_content')
    action = {'replace':args.get('replace') is True, 'kind':kind}
    setup_workflow.invalidate(engine,op,action)
    try:
        if kind == 'dependency':
            import template_dependencies
            template_dependencies.apply(engine,item,source)
        elif kind == 'database':
            choices = _database_choices(engine,item,source)
            selection = args.get('selection', choices[0]['id'] if len(choices) == 1 else None)
            _require(selection in {c['id'] for c in choices}, 'Select a database seed from this verified archive')
            engine.import_database(dict(action, selection=selection))
        else:
            with _incoming(engine,source) as filename:
                action['file'] = filename
                if kind == 'quests' and engine.profile == 'custom':
                    traditional_content.install(engine,action,template_quests=True)
                else:
                    engine.dispatch(op,action)
    except Exception as error:
        setup_workflow.operation_finished(engine,op,action,error=error)
        raise
    try:
        setup_workflow.operation_finished(engine,op,action)
    except (ValueError,OSError) as error:
        engine.log('Template input applied; setup verification needs attention: ' + str(error))


def dispatch(engine, op, args):
    if op == 'template_inputs_status':
        return status(engine)
    file = next((f for f in declarations(engine)['files'] if f['id'] == args.get('id')), None)
    _require(file is not None, 'Choose a file declared for this world')
    if op == 'template_input_download':
        _require('url' in file, 'Choose a local copy of this template file')
        if cached(engine,file) is None:
            with _response(file['url']) as stream:
                size = stream.getheader('Content-Length')
                _save_stream(engine, file, stream, int(size) if size is not None else None)
    elif op == 'template_input_import':
        name = args.get('file')
        _require(isinstance(name,str) and name and Path(name).name == name and name not in ('.','..') and '\\' not in name,
                 'Choose a file from this world’s incoming directory')
        path = custom_deployment.confined(engine, engine.work/'incoming'/name)
        if re.fullmatch(r'[.]trasc-template-[A-Za-z0-9-]+[.]part', name):
            # SAF already streamed this privately owned staging file onto the
            # world filesystem. Verify and promote it without a second copy.
            try:
                _require(custom_deployment.digest(path, engine.check_cancel) == file['sha256'],
                         'SHA-256 mismatch for ' + file['filename'] + '. Choose the declared revision.')
                destination = _cache(engine, file)
                custom_deployment._mkdir(engine, destination.parent)
                engine.check_cancel()
                os.replace(path, destination)
                custom_deployment._fsync(destination.parent)
            finally:
                path.unlink(missing_ok=True)
        else:
            store(engine,file,path)
    elif op == 'template_input_apply':
        _apply(engine,file,args)
    else:
        raise ValueError('Unknown template file operation')
    return status(engine)


def require_declared_content(engine, kind):
    item = next((f for f in declarations(engine)['files'] if f['kind'] == kind), None)
    if item is None:
        return False
    if not _installed(engine, item) or (engine.profile == 'takp' and not takp_runtime._component(engine, kind)['imported']):
        raise ValueError('Apply ' + item['label'] + ' in Template requirements before setting up this world.')
    return True


def guard_setup(engine, operation, args):
    kinds = {f['kind'] for f in declarations(engine)['files']}
    if not kinds:
        return
    component = {'import_database':'database', 'import_maps':'maps', 'import_content':args.get('kind')}.get(operation)
    if operation == 'takp_setup':
        takp_runtime.setup_defaults(engine)
    if (component in kinds or
            (operation in ('setup_matched_install','matched_release_apply') and kinds & {'database','quests','dependency'})):
        raise ValueError('Use Template requirements to apply the files declared for this world before reviewing setup.')
