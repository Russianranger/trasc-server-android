#!/usr/bin/env python3
"""TRASC's local control daemon. Runs inside the app-owned ARM64 rootfs.

Only the Android app receives the randomly generated API token. Processes, SQL,
source builds and file operations never use the user's Termux installation.
"""
import argparse
import contextlib
from datetime import datetime
import gzip
import hashlib
import hmac
import ipaddress
import json
import os
from pathlib import Path, PurePosixPath
import queue
import re
import secrets
import shutil
import signal
import socket
import stat
import subprocess
import tarfile
import threading
import time
import urllib.parse
import urllib.request
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from rule_catalog import KNOWN, metadata, parse_source, validate_value
from managed_content import ManagedContent
import client_addons
import client_dll
import client_toolchain
import client_settings
import client_connection
import client_spellbook
import client_compatibility
import client_identity
import client_launch_compatibility
import custom_deployment
import gameplay_rules
import matched_release
import quest_sync
import opcode_support
import companion
import companion_move
import inventory_bridge
import opcode_repair
import update_checklist
import setup_workflow
import content_baseline
import lon_data
import player_data
import spire
import boat_trial
import ferry_service
import server_ferry
import traditional_content
import traditional_build
import traditional_runtime
import takp_build
import takp_runtime
import peq_database
import era_rules
import client_ui
import bots
import modern_bot_bridge
import source_updates
import offline_sources
import template_inputs
import template_dependencies
from log_retention import rotate

import world_checkpoint
import world_update
import initial_world

VERSION = '0.15.0-beta'
DEFAULT_REPO = matched_release.TRIPTYCH_REPOSITORY
BINARIES = ('world', 'zone', 'loginserver', 'shared_memory', 'ucs', 'eqlaunch', 'queryserv', 'export_client_files')
CLIENT_FILES = ('spells_us.txt', 'dbstr_us.txt', 'SkillCaps.txt', 'BaseData.txt')
MAX_EXTRACT_BYTES = 40 * 1024**3
MAX_FILES = 400000


def _zip_modified_time(item):
    """ZIP DOS times are local wall time; invalid/absent dates stay unknown."""
    try:
        return datetime(*item.date_time).timestamp()
    except (AttributeError, TypeError, ValueError, OverflowError, OSError):
        return None


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.new')
    with tmp.open('w') as f:
        json.dump(value, f, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def safe_path(root, name, must_exist=False):
    """Confine all user/archive paths and reject symlink escapes."""
    root = Path(root).resolve()
    if '\\' in str(name) or '\x00' in str(name):
        raise ValueError('Invalid path')
    p = PurePosixPath(str(name))
    if p.is_absolute() or '..' in p.parts or (p.parts and ':' in p.parts[0]):
        raise ValueError('Path must stay inside the selected directory')
    result = (root / str(p)).resolve()
    if not result.is_relative_to(root):
        raise ValueError('Path escapes the selected directory')
    if must_exist and not result.exists():
        raise ValueError('File does not exist')
    return result


def extract_archive(archive, dest, limit=MAX_EXTRACT_BYTES):
    """Streaming ZIP/tar import with traversal, symlink and expansion limits."""
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    total = count = 0
    def consume(name, size, is_dir, stream, mode=0o644):
        nonlocal total, count
        count += 1
        total += size
        if count > MAX_FILES or total > limit:
            raise ValueError('Archive exceeds the supported import size')
        target = safe_path(dest, name)
        if is_dir:
            target.mkdir(parents=True, exist_ok=True)
            return
        if target == dest:
            raise ValueError('Invalid archive member')
        target.parent.mkdir(parents=True, exist_ok=True)
        if shutil.disk_usage(dest).free < size + 64 * 1024**2:
            raise ValueError('Not enough free space to extract this archive')
        written = 0
        with target.open('wb') as out:
            while True:
                block = stream.read(1024 * 1024)
                if not block:
                    break
                written += len(block)
                if written > size:
                    raise ValueError('Archive size mismatch')
                out.write(block)
        if written != size:
            raise ValueError('Archive is truncated')
        target.chmod(0o755 if mode & 0o111 else 0o644)
    if zipfile.is_zipfile(archive):
        with zipfile.ZipFile(archive) as z:
            for info in z.infolist():
                mode = info.external_attr >> 16
                if stat.S_ISLNK(mode):
                    raise ValueError('Source/maps ZIP contains a symlink; supply ordinary files')
                if info.flag_bits & 1:
                    raise ValueError('Encrypted ZIP files are not supported')
                with z.open(info) as stream:
                    consume(info.filename, info.file_size, info.is_dir(), stream, mode)
    else:
        with tarfile.open(archive, 'r:*') as t:
            for info in t:
                if not (info.isfile() or info.isdir()):
                    raise ValueError('Source/maps archives must contain ordinary files and folders')
                stream = t.extractfile(info) if info.isfile() else None
                with contextlib.closing(stream) if stream else contextlib.nullcontext():
                    consume(info.name, info.size, info.isdir(), stream, info.mode)
    return {'files': count, 'bytes': total}


def github_parts(url, ref=''):
    parsed = urllib.parse.urlparse(url.strip().rstrip('/'))
    if parsed.scheme != 'https' or parsed.hostname != 'github.com' or parsed.username or parsed.password:
        raise ValueError('Use an HTTPS github.com repository link')
    parts = [urllib.parse.unquote(p) for p in parsed.path.split('/') if p]
    if len(parts) < 2 or any(p in ('.', '..') for p in parts):
        raise ValueError('Expected https://github.com/owner/repository')
    owner, repo = parts[0], parts[1].removesuffix('.git')
    if not re.fullmatch(r'[A-Za-z0-9_.-]+', owner) or not re.fullmatch(r'[A-Za-z0-9_.-]+', repo):
        raise ValueError('Invalid repository name')
    if len(parts) > 2:
        if parts[2] != 'tree' or len(parts) < 4:
            raise ValueError('Use a repository or /tree/branch link; use ZIP mode for release downloads')
        ref = ref or '/'.join(parts[3:])
    return owner, repo, ref


def profile_source(url, ref):
    if not re.fullmatch(r'https://github[.]com/[A-Za-z0-9][A-Za-z0-9_.-]{0,99}/[A-Za-z0-9_.-]{1,100}', url):
        raise ValueError('Use an HTTPS GitHub repository URL ending in owner/repository')
    owner, repo, _ = github_parts(url, ref)
    if not repo or repo in ('.', '..'):
        raise ValueError('Use a GitHub repository name')
    if ref and (not re.fullmatch(r'[a-zA-Z0-9_][a-zA-Z0-9._/+-]{0,199}', ref)
            or '..' in ref or '//' in ref or ref.endswith(('.', '/'))
            or any(part.startswith('.') or part.endswith('.lock') for part in ref.split('/'))):
        raise ValueError('Use a valid branch, tag or commit for the source revision')
    return f'https://github.com/{owner}/{repo}', ref


def sql_string(value):
    # Hex literals avoid dependence on the session's backslash escaping mode.
    return "CONVERT(X'%s' USING utf8mb4)" % str(value).encode().hex()


def validate_rule(name, value):
    if name not in KNOWN:
        raise ValueError('Unsupported gameplay rule')
    return validate_value(name, value, metadata(name, KNOWN[name]['type']))


class Engine(ManagedContent):
    def __init__(self, work, profile='custom', instance=None, client_kind=None, source_repo=None, source_ref=None, template_requirements=None):
        if profile not in ('custom', 'traditional', 'takp'):
            raise ValueError('Unknown world profile')
        self.profile = profile
        named = instance is not None
        if named and instance not in ('world1', 'world2', 'world3'):
            raise ValueError('Unknown world slot')
        self.instance = instance if named else profile
        stock_client = 'takp' if profile == 'takp' else 'rof2'
        self.client_kind = client_kind or stock_client
        if self.client_kind not in ((stock_client,) if profile == 'takp' or not named else ('rof2', 'hailstone', 'tob')):
            raise ValueError('This client is incompatible with the selected world template')
        default_repo, default_ref = {
            'custom': (DEFAULT_REPO, 'main'),
            'traditional': (traditional_build.REPOSITORY, traditional_build.REVISION),
            'takp': (takp_build.REPOSITORY, takp_build.REVISION),
        }[profile]
        if source_repo or source_ref:
            if not named:
                raise ValueError('Source template overrides require a named world')
            if not source_repo:
                raise ValueError('Choose a GitHub repository before setting its revision')
            if profile == 'takp':
                raise ValueError('The TAKP template requires its qualified source and database revision')
            default_repo, default_ref = profile_source(source_repo, source_ref or '')
        self.work = Path(work).resolve()
        if self.instance == profile:
            # Resolve any interrupted write before loading settings or starting MariaDB.
            world_checkpoint.recover(self.work, profile)
        self.template_requirements = template_inputs.read(self, template_requirements)
        self.config_path = self.work / 'settings.json'
        existing = json.loads(self.config_path.read_text()) if self.config_path.exists() else None
        if existing is not None and (existing.get('profile', 'custom') != profile
                or existing.get('instance', profile) != self.instance
                or existing.get('client_kind', stock_client) != self.client_kind):
            raise ValueError('Workspace belongs to a different world profile or client')
        if profile != 'takp': content_baseline.recover_maps(self)
        for name in ('incoming', 'sources', 'server', 'maps', 'database', 'backups', 'exports', 'logs', 'run', 'builds', 'client'):
            (self.work / name).mkdir(parents=True, exist_ok=True)
        if self.client_kind == 'rof2': client_dll.recover_sdk(self)
        self.config = existing if existing is not None else {
            'repo': default_repo, 'ref': default_ref, 'ip': '127.0.0.1', 'login_port': 6000 if profile == 'takp' else 5999,
            'workers': 3, 'jobs': 1 if profile in ('traditional', 'takp') else 2, 'database': 'takp' if profile == 'takp' else ('peq' if profile == 'traditional' else 'triune'), 'db_port': 13306,
            'db_password': secrets.token_hex(20), 'server_key': secrets.token_hex(20),
            'database_imported': False, 'rules_pending_restart': False,
        }
        self.config['profile'] = profile
        if named:
            self.config.update(instance=self.instance, client_kind=self.client_kind)
        if profile == 'traditional' or (profile == 'custom' and any(f['kind'] == 'quests' for f in self.template_requirements['files'])):
            traditional_content.recover(self)
        if profile == 'takp': takp_runtime.recover(self)
        if self.client_kind == 'rof2': client_ui.recover(self)
        self.config.setdefault('root_password', secrets.token_hex(20))
        self.save()
        self.processes = {}
        self.companion = companion.Companion()
        self.process_lock = threading.RLock()
        self.db = None
        self.queue = queue.Queue()
        self.jobs = []
        self.current_job = None
        self.cancel = threading.Event()
        self.command = None
        self.log_lock = threading.Lock()
        self.stopping = False
        self.log_path = self.work / 'logs' / 'control.log'
        self.ensure_mysql_options()
        self.source_recovery_error = ''
        try:
            source_updates.recover(self)
        except (ValueError, OSError) as error:
            self.source_recovery_error = str(error)
            self.log('Source update recovery needs attention: ' + str(error))
        self.custom_deployment_recovery_error = ''
        if profile == 'custom':
            try:
                custom_deployment.recover(self)
            except (ValueError, OSError) as error:
                self.custom_deployment_recovery_error = str(error)
                self.log('Custom content recovery needs attention: ' + str(error))
        if profile == 'takp':
            try:
                self.recover_takp_skeletons()
            except (ValueError, OSError) as error:
                self.log('TAKP skeleton recovery needs attention: ' + str(error))
        setup_workflow.initialize(self)
        threading.Thread(target=self.worker, daemon=True).start()
        self.log('Control service ready. Server remains stopped until Start is selected.')
        self.traditional_recovery_error = None
        if profile == 'traditional':
            try:
                traditional_build.recover(self)
                traditional_runtime.recover(self)
            except (ValueError, OSError) as e:
                self.traditional_recovery_error = str(e)
                self.log('Traditional build recovery needs attention: ' + str(e))
        if profile != 'takp':
            try: self.recover_nektulos()
            except (ValueError, OSError) as e: self.log('Nektulos recovery needs attention: ' + str(e))

    def save(self):
        atomic_json(self.config_path, self.config)
        self.config_path.chmod(0o600)

    def log(self, text):
        with self.log_lock:
            if self.log_path.exists() and self.log_path.stat().st_size > 8 * 1024**2:
                rotate(self.log_path)
            with self.log_path.open('a') as f:
                f.write(time.strftime('%Y-%m-%d %H:%M:%S ') + str(text) + '\n')

    def enqueue(self, op, args):
        if args.get('__profile', self.profile) != self.profile:
            raise ValueError('World profile changed. Refresh before continuing.')
        client_identity.guard_operation(self, op)
        if op not in ('initial_world','client_dll_download','client_dll_sdk','stop','setup_scan','export_logs') and initial_world.incomplete(self):
            raise ValueError('Resume Build Initial World or clear this unfinished profile before changing it.')
        lease=self.work/'run/client-dll-building.json'
        if lease.is_file():
            try:
                pid=int(json.loads(lease.read_text())['pid'])
                if pid>0 and Path('/proc',str(pid)).exists():
                    raise ValueError('Stop the client DLL compiler before changing the server workspace')
            except (KeyError, TypeError, json.JSONDecodeError):
                raise ValueError('Invalid compiler state; stop the client runtime before continuing')
        with self.process_lock:
            if op == 'world_update':
                for other in self.jobs:
                    if other['operation'] == op and other['status'] in ('queued','running'):
                        return other
            if any(j['status'] in ('queued', 'running') for j in self.jobs):
                raise ValueError('Another operation is running. Wait for it or cancel it first.')
            job = {'id': secrets.token_hex(6), 'operation': op, 'status': 'queued', 'started': time.time()}
            self.jobs.append(job)
            for old in self.jobs[:-1]:
                if old['operation'] == 'gameplay' or old['operation'].startswith(('spire_', 'opcode_')): old.pop('result', None)
            self.jobs = self.jobs[-20:]
            self.queue.put((job, args))
            return job

    def worker(self):
        while True:
            job, args = self.queue.get()
            self.current_job = job
            self.cancel.clear()
            job['status'] = 'running'
            self.log('Starting ' + job['operation'])
            try:
                rotate(self.work/'logs/operation.log')
                setup_workflow.invalidate(self, job['operation'], args)
                job['result'] = self.dispatch(job['operation'], args)
                try:
                    setup_workflow.operation_finished(self, job['operation'], args)
                except Exception as verification_error:
                    self.log('Setup verification requires attention: ' + str(verification_error))
                    job['verification_error'] = str(verification_error)
                job['status'] = 'done'
                self.log('Completed ' + job['operation'])
            except Exception as e:
                job['status'] = 'error'
                job['error'] = str(e)
                self.log('Failed ' + job['operation'] + ': ' + str(e))
                try: setup_workflow.operation_finished(self, job['operation'], args, error=e)
                except Exception as progress_error: self.log('Could not save setup failure: ' + str(progress_error))
            finally:
                if job['operation']=='initial_world':
                    args.pop('password',None)
                job['finished'] = time.time()
                self.current_job = None
                self.command = None
                self.queue.task_done()

    def check_cancel(self):
        if self.cancel.is_set():
            raise ValueError('Operation cancelled')

    def run(self, args, cwd=None, timeout=7200, input_file=None, output_file=None, private=False):
        self.check_cancel()
        log_name = getattr(self, 'command_log', 'operation.log')
        if not private:
            self.log('Run: ' + ' '.join(str(x) for x in args))
        with (open(input_file, 'rb') if input_file else contextlib.nullcontext(None)) as inp:
            with (open(output_file, 'wb') if output_file else open(self.work / 'logs' / log_name, 'ab')) as out, open(self.work / 'logs' / log_name, 'ab') as errlog:
                p = subprocess.Popen([str(x) for x in args], cwd=cwd or self.work, stdin=inp or subprocess.DEVNULL,
                                     stdout=out, stderr=errlog if output_file else out, start_new_session=True)
                self.command = p
                started = time.monotonic()
                try:
                    while p.poll() is None:
                        if self.cancel.is_set() or time.monotonic() - started > timeout:
                            raise ValueError('Operation cancelled or timed out. See ' + log_name + '.')
                        time.sleep(0.2)
                    self.check_cancel()
                    if p.returncode:
                        raise ValueError(f'Command failed ({p.returncode}): see {log_name}')
                except BaseException:
                    # A wrapper can exit while an extractor/downloader child is still
                    # writing. Always stop the entire session before stage cleanup.
                    with contextlib.suppress(ProcessLookupError): os.killpg(p.pid, signal.SIGTERM)
                    try: p.wait(5)
                    except subprocess.TimeoutExpired: pass
                    finally:
                        with contextlib.suppress(ProcessLookupError): os.killpg(p.pid, signal.SIGKILL)
                        p.wait()
                    raise
                finally:
                    self.command = None

    def download(self, url, target):
        p = urllib.parse.urlparse(url)
        if p.scheme != 'https' or p.username or p.password:
            raise ValueError('Download links must use HTTPS')
        request = urllib.request.Request(url, headers={'User-Agent': 'TRASC-Server/0.1'})
        target = Path(target)
        tmp = target.with_name(target.name + '.part')
        try:
            with urllib.request.urlopen(request, timeout=60) as r, tmp.open('wb') as f:
                if urllib.parse.urlparse(r.url).scheme != 'https':
                    raise ValueError('Insecure download redirect')
                size = int(r.headers.get('Content-Length', '0'))
                count = 0
                mark = 0
                if size > shutil.disk_usage(target.parent).free - 256 * 1024**2:
                    raise ValueError('Not enough space for download')
                while True:
                    self.check_cancel()
                    block = r.read(1024 * 1024)
                    if not block: break
                    count += len(block)
                    if count > MAX_EXTRACT_BYTES: raise ValueError('Download is too large')
                    f.write(block)
                    if count - mark > 32 * 1024**2:
                        self.log(f'Downloaded {count // 1024**2} MiB' + (f' / {size // 1024**2} MiB' if size else ''))
                        mark = count
            os.replace(tmp, target)
        finally:
            tmp.unlink(missing_ok=True)
        return target

    def github_download(self, url, ref, target):
        owner, repo, ref = github_parts(url, ref)
        base = f'https://api.github.com/repos/{owner}/{repo}'
        def get(endpoint):
            request = urllib.request.Request(endpoint, headers={'User-Agent': 'TRASC-Server/0.1'})
            with urllib.request.urlopen(request, timeout=30) as r: return json.load(r)
        if not ref: ref = get(base)['default_branch']
        commit = get(base + '/commits/' + urllib.parse.quote(ref, safe=''))['sha']
        if not re.fullmatch('[0-9a-f]{40}', commit): raise ValueError('Invalid GitHub commit')
        self.log(f'Fetching {owner}/{repo} at {commit}')
        self.download(f'https://codeload.github.com/{owner}/{repo}/zip/{commit}', target)
        return {'repo': f'https://github.com/{owner}/{repo}', 'ref': ref, 'commit': commit}

    def source_root(self):
        current = self.work / 'sources' / 'current'
        if (current / 'Release-NMS-Server' / 'CMakeLists.txt').exists(): return current
        if (current / 'CMakeLists.txt').exists() and (current / 'zone').exists(): return current
        raise ValueError('Import the server source first')

    def import_source(self, args):
        offline_sources.recover_import(self)
        if self.profile == 'takp' and self.server_running():
            raise ValueError('Stop the TAKP server before replacing its source')
        stage = self.work / 'sources' / ('import-' + secrets.token_hex(4))
        metadata = {'imported': time.time(), 'type': 'archive'}
        try:
            if args.get('url'):
                archive = self.work / 'incoming' / 'source-download.zip'
                metadata.update(self.github_download(args['url'], args.get('ref', ''), archive))
                metadata['type'] = 'github'
            else:
                archive = safe_path(self.work / 'incoming', args['file'], True)
            if self.profile in ('traditional', 'takp'):
                digest = hashlib.sha256()
                with archive.open('rb') as stream:
                    for block in iter(lambda: stream.read(1024 * 1024), b''):
                        self.check_cancel()
                        digest.update(block)
                metadata['archive_sha256'] = digest.hexdigest()
            if self.profile == 'takp': traditional_content.validate_archive_members(archive)
            extract_archive(archive, stage)
            self.check_cancel()
            candidate = source_updates.archive_root(stage)
            if self.profile == 'traditional' and (candidate / 'Release-NMS-Server').exists():
                raise ValueError('Choose a traditional EQEmu source tree for this profile')
            if self.profile == 'takp':
                metadata['takp'] = takp_build.qualify_source(candidate, self.check_cancel)
            # Inventory bounds and source path validation must pass before any
            # previously installed source/recovery tree is renamed.
            if (stage / offline_sources.MANIFEST).exists():
                prepared = offline_sources.read_bundle(self, stage, candidate, source_updates.inventory(candidate, self.check_cancel))
                metadata['prepared_source'] = prepared
            offline_sources.prepare_candidate(self, candidate, bool(args.get('url')), metadata=metadata)
            managed_entries = source_updates.inventory(candidate, self.check_cancel)
            atomic_json(candidate / 'trasc-source.json', metadata)
            offline_sources.activate_source(self, stage, candidate, metadata, managed_entries)
            return {'source': metadata, 'databases': self.database_candidates()}
        finally:
            if stage.exists(): shutil.rmtree(stage)

    def import_maps(self, args):
        if self.profile == 'takp': return takp_runtime.import_content(self, dict(args, kind='maps'))
        if self.server_running(): raise ValueError('Stop the server before replacing maps')
        content_baseline.recover_maps(self)
        stage = self.work / ('maps-import-' + secrets.token_hex(4))
        metadata = {'profile': self.profile, 'kind': 'maps', 'imported': time.time()}
        try:
            if args.get('url'):
                archive = self.work / 'incoming/maps-download.zip'
                url = args['url']
                if urllib.parse.urlparse(url).hostname == 'github.com' and '/releases/' not in url and not url.endswith('.zip'):
                    metadata.update(self.github_download(url, args.get('ref', ''), archive))
                else:
                    self.download(url, archive)
                    metadata['url'] = url
            else: archive = safe_path(self.work / 'incoming', args['file'], True)
            metadata['archive_sha256'] = custom_deployment.digest(archive, self.check_cancel)
            unpacked = stage / 'unpacked'
            extract_archive(archive, unpacked)
            roots = [unpacked] + [p for p in unpacked.iterdir() if p.is_dir()]
            roots += [p / 'maps' for p in list(roots) if (p / 'maps').is_dir()]
            matches = [p for p in dict.fromkeys(roots) if any((p / name).is_dir() for name in ('base', 'nav', 'water', 'legacy'))]
            if len(matches) != 1: raise ValueError('Maps archive must contain base/, nav/, water/ or legacy/ folders')
            prepared = stage / 'prepared'
            expected = content_baseline.prepare_maps(self, matches[0], prepared)
            metadata['files'] = len(expected)
            content_baseline.capture(self, prepared, 'maps', metadata, expected)
            backup = content_baseline.activate_maps(self, prepared, metadata)
            return {'files_imported': len(expected), 'previous_files': backup,
                    'message': 'Maps imported with a verified file baseline; previous maps retained as a complete backup.'}
        finally:
            # An unresolved activation journal owns staging until recovery.
            if stage.exists() and not (self.work / content_baseline.MAPS_PENDING).exists():
                shutil.rmtree(stage)

    @contextlib.contextmanager
    def database_stream(self, selected):
        """Open one validated SQL input, retaining streaming for large dumps."""
        file_name, separator, member = selected.partition('!')
        source = safe_path(self.work, file_name, True)
        if source.is_symlink() or not source.is_file():
            raise ValueError('Database inputs must be ordinary files')
        with contextlib.ExitStack() as stack:
            if separator:
                safe_path(self.work / 'incoming', member)
                archive = stack.enter_context(zipfile.ZipFile(source))
                matches = [item for item in archive.infolist() if item.filename == member]
                if len(matches) != 1:
                    raise ValueError('Database archive has a missing or duplicate SQL member')
                item = matches[0]
                if item.is_dir() or stat.S_ISLNK(item.external_attr >> 16) or item.flag_bits & 1:
                    raise ValueError('Database archive SQL parts must be ordinary unencrypted files')
                stream = stack.enter_context(archive.open(item))
                name = member
            else:
                stream = stack.enter_context(source.open('rb'))
                name = source.name
            if name.lower().endswith('.gz'):
                stream = stack.enter_context(gzip.GzipFile(fileobj=stream))
            yield stream

    def database_catalog(self, only=None):
        """Untruncated catalog; bundle validation must not depend on UI limits.

        ``modified`` is Unix seconds: filesystem mtime for SQL/SQL.GZ files,
        the member's recorded local ZIP time for archived inputs, or null when
        that ZIP date is invalid. Complete PEQ bundles use the latest known
        component time, excluding their installer manifest. Metadata discovery
        does not extract or read SQL payloads, nor change the default ordering.
        """
        results = []
        for root in (self.work / 'sources/current', self.work / 'incoming'):
            if not root.exists(): continue
            origin = 'uploaded' if root.name == 'incoming' else 'source'
            for p in (root.rglob('*') if only is None else ([only] if only.is_relative_to(root) else [])):
                if not p.is_file() or p.is_symlink(): continue
                relative = str(p.relative_to(self.work))
                if p.name.lower().endswith(('.sql', '.sql.gz')):
                    info = p.stat()
                    results.append({'id': relative, 'size': info.st_size, 'modified': info.st_mtime,
                                    'kind': 'sql', 'origin': origin})
                elif p.suffix.lower() == '.zip':
                    try:
                        with zipfile.ZipFile(p) as z:
                            for item in z.infolist():
                                if item.filename.lower().endswith(('.sql', '.sql.gz')):
                                    # Validate member names even though import streams one member.
                                    try: safe_path(self.work / 'incoming', item.filename)
                                    except ValueError: continue
                                    if item.is_dir() or stat.S_ISLNK(item.external_attr >> 16) or item.flag_bits & 1:
                                        continue
                                    results.append({'id': relative + '!' + item.filename, 'size': item.file_size,
                                                    'modified': _zip_modified_time(item), 'kind': 'sql', 'origin': origin})
                    except (ValueError, zipfile.BadZipFile): pass
        indexed = {}
        for candidate in results:
            indexed.setdefault(candidate['id'], []).append(candidate)
        catalog = []
        for identifier, matches in indexed.items():
            candidate = dict(matches[0])
            if peq_database.is_wrapper(identifier):
                try:
                    if len(matches) != 1:
                        raise ValueError('Database archive repeats the PEQ bundle manifest')
                    with self.database_stream(identifier) as stream:
                        names = peq_database.parse_manifest(stream)
                    selections = peq_database.component_ids(identifier, names)
                    for part in selections:
                        if part not in indexed:
                            raise ValueError('PEQ bundle is missing ' + PurePosixPath(part.partition('!')[2] or part).name)
                        if len(indexed[part]) != 1:
                            raise ValueError('PEQ bundle has a duplicate SQL part')
                    modified = [indexed[part][0]['modified'] for part in selections
                                if indexed[part][0]['modified'] is not None]
                    candidate.update(kind='peq_bundle', label='Complete PEQ database · 5 parts',
                                     selections=selections, parts=names,
                                     size=sum(indexed[part][0]['size'] for part in selections),
                                     modified=max(modified, default=None))
                except (ValueError, OSError, EOFError, zipfile.BadZipFile) as error:
                    candidate.update(kind='unsupported_bundle', label='Incomplete or unsupported PEQ database', reason=str(error))
            elif len(matches) != 1:
                # A duplicate member name has no unambiguous SQL input to select.
                continue
            catalog.append(candidate)
        bundle_parts = {part for item in catalog if item['kind'] == 'peq_bundle' for part in item['selections']}
        # Complete bundles and all their parts survive the UI's migration limit.
        return sorted(catalog, key=lambda item: (
            -int(item['kind'] == 'peq_bundle'), -int(item['id'] in bundle_parts),
            -int(item['origin'] == 'uploaded'), -int('release-peq' in item['id'].lower()),
            -item['size'], item['id']))

    def database_candidates(self):
        return self.database_catalog()[:1500]

    def ensure_mysql_options(self):
        self.mysql_options = self.work / 'run/mysql.cnf'
        self.mysql_options.write_text('[client]\nuser=root\npassword=' + self.config['root_password'] + '\nprotocol=socket\nsocket=' + str(self.work / 'run/mysql.sock') + '\ndefault-character-set=utf8mb4\n')
        self.mysql_options.chmod(0o600)

    def mysql(self, query, database=True, timeout=30):
        args = ['mariadb', '--defaults-extra-file=' + str(self.mysql_options), '--batch', '--raw']
        if database: args.append(self.config['database'])
        result = subprocess.run(args, input=query, text=True, capture_output=True, timeout=timeout)
        if result.returncode: raise ValueError(result.stderr.strip()[-3000:])
        return result.stdout

    def ensure_db(self, existing_only=False):
        with self.process_lock:
            datadir = self.work / 'database'
            if existing_only and (not self.config.get('database_imported') or not (datadir / 'mysql').is_dir()):
                raise ValueError('An existing imported Custom database is required to read the active LoN rules; no database was created or imported')
            if self.db and self.db.poll() is None: return
            if not (datadir / 'mysql').exists():
                # Android's hostname need not resolve, including during offline setup.
                # --force skips the installer's DNS prerequisite; it does not ignore SQL errors.
                self.run(['mariadb-install-db', '--no-defaults', '--user=root',
                    '--datadir=' + str(datadir), '--auth-root-authentication-method=normal',
                    '--skip-test-db', '--force', '--skip-name-resolve',
                    '--innodb-use-native-aio=0', '--innodb-flush-method=fsync'], timeout=240)
            if not re.fullmatch(r'[0-9a-f]{40}', self.config['root_password']):
                raise ValueError('Invalid managed root credential')
            init = self.work / 'run/mysql-init.sql'
            if not existing_only:
                init.write_text("ALTER USER 'root'@'localhost' IDENTIFIED BY '" + self.config['root_password'] + "';\nDELETE FROM mysql.global_priv WHERE User='' OR (User='root' AND Host<>'localhost');\nFLUSH PRIVILEGES;\n")
                init.chmod(0o600)
            rotate(self.work/'logs/mariadb.log')
            log = open(self.work / 'logs/mariadb.log', 'ab')
            self.db = subprocess.Popen(['mariadbd', '--no-defaults', '--user=root', '--datadir=' + str(datadir),
                *([] if existing_only else ['--init-file=' + str(init)]),
                '--socket=' + str(self.work / 'run/mysql.sock'), '--pid-file=' + str(self.work / 'run/mysql.pid'),
                '--bind-address=127.0.0.1', '--port=' + str(self.config['db_port']), '--skip-name-resolve',
                '--innodb-buffer-pool-size=128M', '--innodb-flush-method=fsync', '--innodb-use-native-aio=0',
                '--performance-schema=OFF', '--max-connections=64', '--tmpdir=/tmp'], stdout=log, stderr=log)
            log.close()
            for _ in range(180):
                if self.db.poll() is not None: raise ValueError('MariaDB stopped during startup; see mariadb.log')
                try:
                    self.mysql('SELECT 1;', database=False)
                    break
                except (ValueError, subprocess.TimeoutExpired): time.sleep(0.5)
            else: raise ValueError('MariaDB did not become ready')
            if existing_only:
                return  # This path issues SELECT readiness/rule lookups only.
            if not re.fullmatch(r'[0-9a-f]{40}', self.config['db_password']):
                raise ValueError('Invalid managed database credential')
            password = "'" + self.config['db_password'] + "'"
            self.mysql(f"CREATE DATABASE IF NOT EXISTS `{self.config['database']}` CHARACTER SET utf8mb4; CREATE USER IF NOT EXISTS 'trasc'@'127.0.0.1' IDENTIFIED BY {password}; ALTER USER 'trasc'@'127.0.0.1' IDENTIFIED BY {password}; GRANT ALL ON `{self.config['database']}`.* TO 'trasc'@'127.0.0.1';", database=False)

    def import_database(self, args):
        if self.profile == 'takp' and not args.get('_takp_restore'):
            raise ValueError('Use Initialize TAKP database for the complete TAKP seed and bot migrations')
        if self.server_running(): raise ValueError('Stop the server before importing a database')
        selection = args['selection']
        if not isinstance(selection, str): raise ValueError('Choose a database seed')
        selections = args.get('selections', [selection])
        if not isinstance(selections, list) or not selections or len(selections) > 16 or any(not isinstance(x, str) for x in selections) or len(set(selections)) != len(selections):
            raise ValueError('Choose up to 16 distinct SQL files in seed order')
        candidates = {candidate['id']: candidate for candidate in self.database_catalog()}
        if selection not in candidates: raise ValueError('Selected database is no longer available')
        candidate = candidates[selection]
        if candidate['kind'] == 'unsupported_bundle':
            raise ValueError(candidate['reason'])
        if candidate['kind'] == 'peq_bundle':
            if self.profile != 'traditional':
                raise ValueError('Complete PEQ seed bundles belong to Traditional EQEmu')
            if selections not in ([selection], candidate['selections']):
                raise ValueError('Import the complete PEQ bundle in its validated seed order')
            selections = candidate['selections']
        elif selection not in selections:
            raise ValueError('Selected database must belong to the SQL import list')
        if self.profile != 'traditional' and selections != [selection]:
            raise ValueError('Split seed bundles belong to Traditional EQEmu')
        if any(x not in candidates for x in selections): raise ValueError('Selected database is no longer available')
        if any(candidates[x]['kind'] != 'sql' for x in selections):
            raise ValueError('Choose SQL files or one complete PEQ bundle')
        self.ensure_db()
        if self.config['database_imported']:
            if not args.get('replace'): raise ValueError('Database exists. Enable replacement; a backup will be made first.')
            player_backup = player_data.export_players(self, {})['file'] if self.profile != 'takp' else None
            self.backup_database({})
        else:
            player_backup = None
        dump = self.work / 'run' / ('selected-database-' + secrets.token_hex(4) + '.sql')
        try:
            count = 0
            with dump.open('wb') as out:
                for selected in selections:
                    with self.database_stream(selected) as stream:
                        while True:
                            self.check_cancel()
                            b = stream.read(1024 * 1024)
                            if not b: break
                            count += len(b)
                            if count > MAX_EXTRACT_BYTES: raise ValueError('SQL dump is too large')
                            out.write(b)
                        out.write(b'\n')
            # Strip only mysqldump's database-selection directives, retaining all seed data.
            normalized = self.work / 'run/database-import.sql'
            with dump.open('rb') as inp, normalized.open('wb') as out:
                for line in inp:
                    upper = line.lstrip().upper()
                    if upper.startswith((b'CREATE DATABASE ', b'USE `', b'USE ')): continue
                    if re.match(rb'^(?:SOURCE(?:\s|;|$)|\\\.)', upper):
                        raise ValueError('SQL SOURCE commands cannot be imported. Choose a complete PEQ bundle or a standalone dump.')
                    out.write(line)
            self.config['database_imported'] = False
            self.save()
            db = self.config['database']
            self.mysql(f'DROP DATABASE IF EXISTS `{db}`; CREATE DATABASE `{db}` CHARACTER SET utf8mb4;', database=False)
            self.run(['mariadb', '--defaults-extra-file=' + str(self.mysql_options), db], input_file=normalized, private=True)
            tables = self.mysql('SHOW TABLES;')
            required = ('account', 'character_data', 'rule_values', 'rule_sets', 'variables', 'launcher')
            if any(t not in tables.splitlines() for t in required):
                raise ValueError('Import finished but required server tables are missing. Choose the full database seed.')
            self.config.update(database_imported=True, database_source=selection, database_sources=selections,
                               bot_database_epoch=secrets.token_hex(16))
            self.save()
            return {'imported': selection, 'player_backup':player_backup, 'message':'Database imported.' + (' Player/account snapshot retained at '+player_backup+'. Restore it from Database → Player data when ready.' if player_backup else '')}
        finally:
            dump.unlink(missing_ok=True)
            (self.work / 'run/database-import.sql').unlink(missing_ok=True)

    def backup_database(self, args):
        self.ensure_db()
        name = 'database-' + time.strftime('%Y%m%d-%H%M%S') + '-' + secrets.token_hex(2) + '.sql'
        target = self.work / 'backups' / name
        self.run(['mariadb-dump', '--defaults-extra-file=' + str(self.mysql_options), '--lock-all-tables', '--routines', '--events', '--triggers', self.config['database']], output_file=target, private=True)
        packed = target.with_suffix('.sql.gz')
        with target.open('rb') as src, gzip.open(packed, 'wb') as dst: shutil.copyfileobj(src, dst)
        target.unlink()
        return {'file': str(packed.relative_to(self.work))}

    def restore_database(self, args):
        source = safe_path(self.work, args['file'], True)
        if not source.is_relative_to(self.work / 'backups'): raise ValueError('Select a database backup')
        incoming = self.work / 'incoming' / source.name
        shutil.copy2(source, incoming)
        result = self.import_database({'selection': str(incoming.relative_to(self.work)), 'replace': True,
                                      '_takp_restore': self.profile == 'takp'})
        if self.profile == 'takp':
            takp_runtime.verify_database(self)
            self.config['takp_local_accounts'] = int(takp_runtime._rows(self, 'SELECT COUNT(*) FROM tblLoginServerAccounts;')[0][0])
            self.save()
        return result

    def restore_player_data(self, args):
        result = player_data.restore_players(self, args)
        # A restored roster must not reuse a pending creation/social preview
        # from the newer database, even when its character IDs match again.
        self.config['bot_database_epoch'] = secrets.token_hex(16)
        self.save()
        return result

    def build(self, args):
        # Shared by Custom, Traditional, TAKP and setup/update plans. Keep compiler
        # output separate from subsequent imports, backups and maintenance tasks.
        log_path = self.work / 'logs/server-build.log'
        rotate(log_path)
        previous = getattr(self, 'command_log', 'operation.log')
        self.command_log = 'server-build.log'
        try:
            with log_path.open('a') as output:
                output.write(time.strftime('%Y-%m-%d %H:%M:%S ') + 'Building ' + self.profile + ' server\n')
            template_dependencies.require(self)
            self._offline_cold_source = False
            result = self._build(args)
            if self._offline_cold_source:
                import offline_build
                try:
                    offline_build.record_cold_build(self)
                except (OSError, ValueError, KeyError) as error:
                    self.log('Build staged, but offline qualification evidence could not be saved: ' + str(error))
            with log_path.open('a') as output: output.write('Server build completed.\n')
            return result
        except Exception as error:
            with log_path.open('a') as output: output.write('Server build failed: ' + str(error) + '\n')
            raise
        finally:
            self.command_log = previous

    def _build(self, args):
        if self.profile == 'takp': return takp_build.build(self, args)
        if self.profile == 'traditional': return traditional_build.build(self, args)
        root = self.source_root()
        if self.server_running(): raise ValueError('Stop the server before compiling')
        server = root / 'Release-NMS-Server' if (root / 'Release-NMS-Server').is_dir() else root
        jobs = int(args.get('jobs', self.config['jobs']))
        if not 1 <= jobs <= 4: raise ValueError('Choose 1–4 build jobs for this device')
        missing = offline_sources.custom_missing(root)
        if missing:
            raise ValueError('Source lacks bundled dependencies: ' + missing[0] + '. Import a complete source ZIP including submodules.')
        before_patches = source_updates.inventory(root, self.check_cancel)
        ferry_support = server_ferry.prepare(server)
        bot_creation_bridge, bot_creation_bridge_unavailable = None, None
        try:
            bot_creation_bridge = modern_bot_bridge.prepare(server, 'custom')
        except modern_bot_bridge.UnsupportedSource as error:
            # A pristine, otherwise supported Custom server may still compile
            # without this optional capability. Already patched/tampered source
            # is never treated as an unsupported pristine revision.
            if (server / 'zone/trasc-bot-bridge.json').exists(): raise
            bot_creation_bridge_unavailable = str(error)
            self.log('Offline bot generation unavailable for this source: ' + str(error))
        inventory_support = inventory_bridge.prepare(server, 'custom')
        if not inventory_support:
            self.log('Second-screen Move unavailable for this server source. Live EQ remains available.')
        # The adapters have just independently verified their managed patches.
        # Record them so a future source delta can distinguish them from edits.
        source_updates.remember_patch_outputs(self, before_patches)
        self.config['jobs'] = jobs
        self.save()
        options = ('-DCMAKE_BUILD_TYPE=Release',
            '-DEQEMU_BUILD_LOGIN=ON', '-DEQEMU_BUILD_SERVER=ON', '-DEQEMU_BUILD_CLIENT_FILES=ON',
            '-DEQEMU_PREFER_LUA=ON', '-DLUA_INCLUDE_DIR=/usr/include/lua5.1',
            '-DLUA_LIBRARY=/usr/lib/aarch64-linux-gnu/liblua5.1.so')
        runtime_identity = source_updates.custom_runtime_identity(self)
        compatibility = source_updates.cache_identity('custom', runtime_identity, 'custom-ninja-v1', server, options)
        build = self.work / 'builds/current'
        pointer = self.work / 'builds/custom-cache.json'
        verification_root = getattr(self, '_offline_verify_root', None)
        if verification_root is not None:
            build = verification_root / 'objects'
        elif pointer.exists():
            value = source_updates._read(pointer)
            name = value.get('directory', '')
            if not re.fullmatch(r'current(?:-[0-9a-f]{12})?', str(name)):
                raise ValueError('Invalid Custom compiler-cache receipt')
            build = self.work / 'builds' / name
        try:
            source_updates.ensure_cache(self, build, compatibility, server, options, incremental=args.get('incremental') is True)
        except ValueError:
            if args.get('incremental') is True: raise
            build = self.work / 'builds' / ('current-' + compatibility[:12])
            source_updates.ensure_cache(self, build, compatibility, server, options)
        if verification_root is None:
            atomic_json(pointer, {'format': 1, 'directory': build.name})
        source_tree = source_updates.identity(source_updates.inventory(root, self.check_cancel))
        source_info = json.loads((root / 'trasc-source.json').read_text())
        traditional_build._cmake(self, ['-S', str(server), '-B', str(build), '-G', 'Ninja', *options], 600)
        traditional_build._cmake(self, ['--build', str(build), '--parallel', str(jobs), '--target', *BINARIES], 24*3600)
        if (source_tree != source_updates.identity(source_updates.inventory(root, self.check_cancel))
                or source_info != json.loads((root / 'trasc-source.json').read_text())
                or runtime_identity != source_updates.custom_runtime_identity(self)):
            raise ValueError('Source or compiler runtime changed during compilation; previous staged binaries are preserved')
        stage = self.work / ('server/bin.custom-preparing-' + secrets.token_hex(8))
        stage.mkdir()
        try:
            hashes = {}
            for name in BINARIES:
                self.check_cancel()
                matches = [p for p in build.rglob(name) if p.is_file() and 'CMakeFiles' not in p.parts]
                if len(matches) != 1: raise ValueError('Cannot locate built binary: ' + name)
                with matches[0].open('rb') as binary: header = binary.read(20)
                if len(header) != 20 or header[:4] != b'\x7fELF' or header[4] != 2 or int.from_bytes(header[18:20], 'little') != 183:
                    raise ValueError(name + ' is not an ARM64 ELF binary')
                shutil.copy2(matches[0], stage / name)
                (stage / name).chmod(0o755)
                hashes[name] = source_updates._digest(stage / name, self.check_cancel)
                with (stage / name).open('rb') as stream: os.fsync(stream.fileno())
            atomic_json(stage / 'build-info.json', {'source': source_info, 'built': time.time(), 'app': VERSION,
                'client_compatibility': self.client_compatibility_record(),
                'ferry_support': ferry_support, 'bot_creation_bridge': bot_creation_bridge,
                'world_target': getattr(self, '_world_target', None),
                'inventory_bridge': inventory_support,
                'bot_creation_bridge_unavailable': bot_creation_bridge_unavailable,
                'binaries': hashes, 'source_tree_sha256': source_tree,
                'runtime_identity': runtime_identity, 'cache_identity': compatibility,
                'zone_sha256': server_ferry.digest(stage / 'zone')})
            if (source_tree != source_updates.identity(source_updates.inventory(root, self.check_cancel))
                    or source_info != json.loads((root / 'trasc-source.json').read_text())
                    or runtime_identity != source_updates.custom_runtime_identity(self)):
                raise ValueError('Source or compiler runtime changed while staging; previous staged and deployed binaries are preserved')
            source_updates.promote_custom_stage(self, stage)
        finally:
            if stage.exists(): shutil.rmtree(stage)
        return {'message': 'Build passed. Stop the server, then select Deploy build.' +
                (' Offline bot generation is unavailable for this source: ' + bot_creation_bridge_unavailable if bot_creation_bridge_unavailable else ''),
                'staged': True, 'bot_creation_bridge_unavailable': bot_creation_bridge_unavailable}

    def deploy(self, args):
        template_dependencies.require(self)
        if self.profile == 'takp': return takp_runtime.deploy(self, args)
        if self.profile == 'traditional': return traditional_runtime.deploy(self, args)
        if self.server_running(): raise ValueError('Stop the server before deploying binaries')
        stage = self.work / 'server/bin.staged'
        if not all((stage / x).exists() for x in BINARIES): raise ValueError('Complete a successful build first')
        build_info = json.loads((stage / 'build-info.json').read_text())
        if build_info.get('binaries'):
            if build_info.get('source_tree_sha256') != source_updates.identity(source_updates.inventory(self.source_root(), self.check_cancel)):
                raise ValueError('Source changed since compilation; keep the previous staged build and compile again')
            for name in BINARIES:
                if source_updates._digest(stage / name, self.check_cancel) != build_info['binaries'].get(name):
                    raise ValueError('Staged binary changed since compilation: ' + name)
        self.sync_content(args)
        self.write_config()
        current, previous = self.work / 'server/bin', self.work / 'server/bin.previous'
        if previous.exists(): shutil.rmtree(previous)
        if current.exists(): os.replace(current, previous)
        os.replace(stage, current)
        return {'message': 'Binaries deployed. The previous binaries are available for rollback.'}

    def source_update_preview(self, args):
        return source_updates.preview(self, args)

    def source_update_apply(self, args):
        return source_updates.apply(self, args)

    def build_update(self, args):
        source_updates.recover(self)
        if 'allow_fresh' in args and not isinstance(args['allow_fresh'], bool):
            raise ValueError('Choose the explicit fresh-cache build option')
        return self.build(dict(args, incremental=args.get('allow_fresh') is not True))

    def deploy_update(self, args):
        if not source_updates.staged_ready(self):
            raise ValueError('Compile the current updated source successfully before deploying; earlier staged and deployed binaries are preserved')
        return self.deploy(args)

    def rollback(self, args):
        if self.profile == 'takp': return takp_runtime.rollback(self, args)
        if self.profile == 'traditional': return traditional_runtime.rollback(self, args)
        if self.server_running(): raise ValueError('Stop the server before rollback')
        current, previous, temp = self.work / 'server/bin', self.work / 'server/bin.previous', self.work / 'server/bin.swap'
        if not previous.exists(): raise ValueError('No previous build available')
        os.replace(current, temp)
        os.replace(previous, current)
        os.replace(temp, previous)
        return {'message': 'Previous binaries restored. Database migrations may require restoring the matching backup.'}

    def sync_content(self, args):
        if self.profile == 'takp': return takp_runtime.sync_content(self)
        if self.profile == 'traditional': return traditional_runtime.sync_content(self)
        root = self.source_root()
        runtime = self.work / 'server'
        src = root / 'Release-NMS-Server' if (root / 'Release-NMS-Server').is_dir() else root
        # Existing editable quests and maps are never silently overwritten on a build.
        template_inputs.require_declared_content(self, 'quests')
        if not (runtime / 'quests').exists():
            quests = root / 'Release-NMS-Quests'
            if not quests.exists(): raise ValueError('Source import is missing Release-NMS-Quests')
            shutil.copytree(quests, runtime / 'quests')
            if (root / 'Release-NMS-Plugins').exists(): shutil.copytree(root / 'Release-NMS-Plugins', runtime / 'quests/plugins', dirs_exist_ok=True)
        for name in ('maps',):
            dest = runtime / name
            if not dest.exists(): dest.symlink_to(self.work / name, target_is_directory=True)
        for folder in ('shared', 'logs', 'export'): (runtime / folder).mkdir(exist_ok=True)
        if not (runtime / 'eqemu_config.json').exists() and not (self.work / 'eqemu_config.json').exists():
            example = src / 'eqemu_config.json.example'
            if example.exists(): shutil.copy2(example, runtime / 'eqemu_config.json')
        opcode_support.install_missing(self)
        if not (runtime / 'login.json').exists():
            example = src / 'login.json.example'
            if example.exists(): shutil.copy2(example, runtime / 'login.json')

    def write_config(self):
        if self.profile == 'takp': return takp_runtime.write_config(self)
        if self.profile == 'traditional': return traditional_runtime.write_config(self)
        runtime = self.work / 'server'
        cfg_path = runtime / 'eqemu_config.json'
        if not cfg_path.exists() and (self.work / 'eqemu_config.json').exists():
            cfg_path = self.work / 'eqemu_config.json'
        custom_deployment.confined(self, cfg_path)
        existing_config = cfg_path.exists()
        cfg = json.loads(cfg_path.read_text()) if cfg_path.exists() else {}
        server = cfg.setdefault('server', {})
        world = server.setdefault('world', {})
        world.update(shortname='TRASC', longname='Triptych on Android', address=self.config['ip'], localaddress=self.config['ip'], key=self.config['server_key'])
        world['loginserver'] = {'host': '127.0.0.1', 'port': 5998, 'account': '', 'password': '', 'legacy': 0}
        world.pop('loginserver1', None)
        world['tcp'] = {'ip': '127.0.0.1', 'port': 9000}
        world['telnet'] = {'ip': '127.0.0.1', 'port': 9002, 'enabled': False}
        world['http'] = {'enabled': False, 'port': 9080, 'mimefile': 'mime.types'}
        db = {'host': '127.0.0.1', 'port': self.config['db_port'], 'username': 'trasc', 'password': self.config['db_password'], 'db': self.config['database']}
        server['database'] = db.copy()
        server['qsdatabase'] = db.copy()
        server['content_database'] = db.copy()
        server['zones'] = {'defaultstatus': 0, 'ports': {'low': 7000, 'high': 7100}}
        server['ucs'] = {'host': self.config['ip'], 'port': 7778}
        server['queryserver'] = {'host': '127.0.0.1', 'port': 9003}
        directories = server.setdefault('directories', {})
        if not isinstance(directories, dict): raise ValueError('Invalid server directory configuration')
        # Preserve reviewed quest/plugin/module targets, including search-path arrays.
        for key, value in {'maps': 'maps', 'quests': 'quests',
                           'plugins': 'plugins' if existing_config else 'quests/plugins',
                           'lua_modules': 'lua_modules' if existing_config else 'quests/lua_modules',
                           'patches': '.', 'opcodes': '.', 'shared_memory': 'shared/', 'logs': 'logs'}.items():
            directories.setdefault(key, value)
        server.setdefault('launcher', {})['exe'] = str(runtime / 'bin/zone')
        server['auto_database_updates'] = True
        atomic_json(cfg_path, cfg)
        cfg_path.chmod(0o600)
        login_path = runtime / 'login.json'
        login = json.loads(login_path.read_text()) if login_path.exists() else {}
        login['database'] = {'host': '127.0.0.1', 'port': self.config['db_port'], 'user': 'trasc', 'password': self.config['db_password'], 'db': self.config['database']}
        login.setdefault('general', {})['eqemu_loginserver_address'] = f"{self.config['ip']}:{self.config['login_port']}"
        login.setdefault('worldservers', {}).update(unregistered_allowed=True, reject_duplicate_servers=False)
        login.setdefault('account', {})['auto_create_accounts'] = True
        login.setdefault('web_api', {})['enabled'] = False
        atomic_json(login_path, login)
        login_path.chmod(0o600)

    def server_running(self):
        return any(p.poll() is None for p in self.processes.values())

    def launch(self, name, *args):
        runtime = self.work / 'server'
        rotate(self.work/'logs'/(name+'.log'))
        env = companion_move.launch_environment(self, inventory_bridge.deployed) if name == 'eqlaunch' else None
        with open(self.work / 'logs' / (name + '.log'), 'ab') as out:
            p = subprocess.Popen([str(runtime / 'bin' / name), *args], env=env, cwd=runtime, stdin=subprocess.DEVNULL, stdout=out, stderr=out, start_new_session=True)
        self.processes[name] = p
        return p

    def start(self, args):
        if self.profile == 'takp': return takp_runtime.start(self, args)
        if self.profile == 'traditional': return traditional_runtime.start(self, args)
        matched_release.require_complete(self)
        world_update.guard_start(self)
        self.recover_nektulos()
        if self.server_running(): raise ValueError('Server processes are already running')
        if not self.config['database_imported']: raise ValueError('Import the full database seed first')
        if not all((self.work / 'server/bin' / x).exists() for x in BINARIES): raise ValueError('Build and deploy the server first')
        if not (self.work / 'maps/base').exists(): raise ValueError('Import the maps before starting the server')
        self.ensure_db()
        active = world_checkpoint.active(self)
        if active:
            world_update.check_database(self, active)
        # Protect player data before the engine applies upstream schema migrations.
        self.backup_database({})
        self.write_config()
        gameplay_rules.migrate(self)
        ferry_service.boot(self)
        self.mysql("INSERT INTO launcher (name,dynamics) VALUES ('trasc',%d) ON DUPLICATE KEY UPDATE dynamics=VALUES(dynamics);" % int(self.config['workers']))
        if active:
            return world_update.launch_migrated(self)
        return self._launch_custom()

    def _launch_custom(self):
        # Shared by Play and the post-migration startup test.
        try:
            runtime = self.work / 'server'
            self.run([runtime / 'bin/shared_memory'], cwd=runtime, timeout=600)
            self.launch('loginserver')
            self.launch('world')
            # Wait for world's interserver TCP endpoint, including its migrations.
            for _ in range(600):
                self.check_cancel()
                if self.processes['world'].poll() is not None: raise ValueError('World stopped; inspect world.log')
                if self.processes['loginserver'].poll() is not None: raise ValueError('Login server stopped; inspect loginserver.log')
                try:
                    with socket.create_connection(('127.0.0.1', 9000), timeout=1): break
                except OSError: time.sleep(1)
            else: raise ValueError('World did not become ready within ten minutes')
            for name in ('ucs', 'queryserv'): self.launch(name)
            # eqlaunch overwrites its fixed zone stdout files when workers start.
            for path in (runtime/'logs').glob('zone-dynamic_*.log'):
                if re.fullmatch(r'zone-dynamic_\d+\.log', path.name):
                    rotate(path)
            self.launch('eqlaunch', 'trasc')
            time.sleep(3)
            failed = [n for n,p in self.processes.items() if p.poll() is not None]
            if failed: raise ValueError('Processes stopped during startup: ' + ', '.join(failed))
            self.config['rules_pending_restart'] = False
            self.save()
            return {'message': 'Server started. Verify zone readiness in server logs.', 'endpoint': f"{self.config['ip']}:{self.config['login_port']}"}
        except Exception:
            self.stop({})
            raise

    def stop(self, args):
        self.log('Server shutdown requested; saving zones before stopping services')
        self.stopping = True
        incomplete = []
        try:
            # This fork's eqlaunch kills remaining zones almost immediately on exit.
            # Pause its restart loop and give its children time to save before exiting it.
            launcher = self.processes.get('eqlaunch')
            if launcher and launcher.poll() is None:
                launcher.send_signal(signal.SIGSTOP)
                try:
                    children = []
                    for entry in Path('/proc').iterdir():
                        if not entry.name.isdigit(): continue
                        try:
                            status = (entry / 'stat').read_text().rsplit(')', 1)[1].split()
                            if int(status[1]) == launcher.pid and status[0] != 'Z': children.append(int(entry.name))
                        except (OSError, ValueError): continue
                    for pid in children:
                        with contextlib.suppress(ProcessLookupError): os.kill(pid, signal.SIGTERM)
                    deadline = time.monotonic() + 90
                    while children and time.monotonic() < deadline:
                        alive = []
                        for pid in children:
                            try:
                                state = Path(f'/proc/{pid}/stat').read_text().rsplit(')',1)[1].split()[0]
                                if state != 'Z': alive.append(pid)
                            except OSError: pass
                        children = alive
                        if children: time.sleep(0.25)
                    if children:
                        self.log('Zone shutdown timed out for PIDs ' + str(children) + '; saved state may be incomplete')
                        incomplete.append('zone shutdown timed out')
                    launcher.send_signal(signal.SIGTERM)
                finally:
                    with contextlib.suppress(ProcessLookupError): launcher.send_signal(signal.SIGCONT)
            for name in ('eqlaunch', 'ucs', 'queryserv', 'loginserver', 'world'):
                p = self.processes.get(name)
                if p and p.poll() is None:
                    p.send_signal(signal.SIGTERM)
                    try: p.wait(timeout=90 if name == 'eqlaunch' else 30)
                    except subprocess.TimeoutExpired:
                        self.log(name + ' did not stop gracefully; terminating its process group')
                        incomplete.append(name + ' required forced termination')
                        os.killpg(p.pid, signal.SIGKILL)
                        p.wait()
            self.processes.clear()
            if not incomplete:
                companion_move.shutdown(self)
            self.log('Server shutdown completed; errors=' + str(incomplete))
            return {'message': 'Server stopped. Database remains available for editing and backup.', 'clean_shutdown': not incomplete, 'shutdown_errors': incomplete}
        finally: self.stopping = False

    def shutdown(self):
        self.log('Runtime shutdown requested')
        self.cancel.set()
        if self.command and self.command.poll() is None:
            with contextlib.suppress(ProcessLookupError): os.killpg(self.command.pid, signal.SIGTERM)
        self.queue.join()
        self.stop({})
        if self.db and self.db.poll() is None:
            self.db.send_signal(signal.SIGTERM)
            try: self.db.wait(45)
            except subprocess.TimeoutExpired:
                self.log('MariaDB did not stop within 45 seconds')
                self.db.kill()
        self.log('Runtime shutdown completed')

    def gameplay(self, args):
        self.ensure_db()
        sets = self.mysql('SELECT ruleset_id,name FROM rule_sets ORDER BY ruleset_id;')
        selected = args.get('ruleset')
        active_rows = self.mysql("SELECT value FROM variables WHERE varname='RuleSet' LIMIT 1;").splitlines()[1:]
        active_name = active_rows[0] if active_rows else 'default'
        rows = [line.split('\t', 1) for line in sets.splitlines()[1:]]
        # The server resolves the set named 'default'; PEQ does not require ID 0.
        default_id = next((int(row[0]) for row in rows if row[1] == 'default'), None)
        if default_id is None: raise ValueError('The database has no ruleset named default')
        if selected is None:
            selected = next((int(row[0]) for row in rows if row[1] == active_name), None)
            if selected is None: raise ValueError('Unknown active ruleset: ' + active_name)
        selected = int(selected)
        if selected not in [int(r[0]) for r in rows]: raise ValueError('Unknown ruleset')
        # Apply default values first, then selected overrides, regardless of ID order.
        rules = self.mysql('SELECT ruleset_id,HEX(CONVERT(rule_name USING utf8mb4)),HEX(CONVERT(COALESCE(rule_value,\'\') USING utf8mb4)),HEX(CONVERT(COALESCE(notes,\'\') USING utf8mb4)) FROM rule_values ORDER BY (ruleset_id=%d),rule_name;' % selected)
        length_rows = self.mysql("SELECT CHARACTER_MAXIMUM_LENGTH FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='rule_values' AND COLUMN_NAME='rule_value';").splitlines()[1:]
        max_length = int(length_rows[0]) if length_rows else 128
        catalog = {}
        try:
            root = self.source_root()
            header = root / 'Release-NMS-Server/common/ruletypes.h'
            if not header.exists(): header = root / 'common/ruletypes.h'
            if header.is_file() and header.stat().st_size < 4 * 1024**2:
                catalog = parse_source(header.read_text(errors='replace'))
        except ValueError: pass
        values = {}
        for line in rules.splitlines()[1:]:
            cols = line.split('\t')
            if len(cols) != 4: continue
            set_id = int(cols[0])
            name, value, notes = [bytes.fromhex(c).decode('utf-8') for c in cols[1:]]
            if name not in catalog:
                kind = KNOWN.get(name, {}).get('type', 'string')
                catalog[name] = metadata(name, kind, notes)
            if set_id in (default_id, selected):
                values[name] = {'value': value, 'ruleset': set_id}
        for name, spec in catalog.items():
            spec['max_length'] = max_length
            if name not in values:
                values[name] = {'value': spec.get('default'), 'ruleset': None}
        launchers = self.mysql('SELECT name,dynamics FROM launcher;')
        return {'rulesets': [{'id':int(r[0]),'name':r[1]} for r in rows], 'selected': selected, 'active_name': active_name, 'values': values, 'metadata': catalog, 'launchers': launchers}

    def save_gameplay(self, args):
        self.ensure_db()
        ruleset = int(args['ruleset'])
        current = self.gameplay({'ruleset': ruleset})
        queries = []
        errors = []
        for name, value in args.get('values', {}).items():
            if name not in current['metadata']:
                errors.append(name + ': this rule is no longer in the database or source'); continue
            try: value = validate_value(name, value, current['metadata'][name], current['metadata'][name]['max_length'])
            except ValueError as e: errors.append(str(e)); continue
            queries.append(f'INSERT INTO rule_values (ruleset_id,rule_name,rule_value,notes) VALUES ({ruleset},{sql_string(name)},{sql_string(value)},\'TRASC GUI\') ON DUPLICATE KEY UPDATE rule_value=VALUES(rule_value);')
        raw_workers = str(args.get('workers', self.config['workers']))
        if not re.fullmatch(r'\d+', raw_workers): raise ValueError('Dynamic zone workers: enter a whole number from 1 to 20')
        workers = int(raw_workers)
        if not 1 <= workers <= 20: errors.append('Dynamic zone workers: choose 1–20 workers')
        if errors: raise ValueError('\n'.join(errors))
        if queries: self.backup_database({})
        self.mysql('START TRANSACTION;' + ''.join(queries) + 'COMMIT;')
        self.config.update(workers=workers, rules_pending_restart=True)
        self.save()
        return {'message': 'Saved. Restart the server to apply consistently to all processes. Existing saved zone state is retained.'}

    def prepare_session_backup(self, args):
        """Quiesce everything before Android reads the runtime and database files."""
        stopped = self.stop({})
        if not stopped['clean_shutdown']:
            raise ValueError('Complete backup preparation stopped: ' + ', '.join(stopped['shutdown_errors']) + '. Inspect the shutdown logs before retrying.')
        snapshot = self.backup_database({}) if self.config['database_imported'] else None
        if self.db and self.db.poll() is None:
            self.db.send_signal(signal.SIGTERM)
            try: self.db.wait(90)
            except subprocess.TimeoutExpired:
                raise ValueError('MariaDB did not shut down cleanly; session backup was not created') from None
            if self.db.returncode != 0:
                raise ValueError('MariaDB shutdown failed; inspect mariadb.log before creating a session backup')
        self.db = None
        return {'snapshot': snapshot, 'message': 'Server and database are stopped and ready for complete backup.'}

    def network(self, args):
        if self.server_running(): raise ValueError('Stop the server before changing network addresses')
        ip = str(ipaddress.ip_address(args['ip']))
        if ':' in ip: raise ValueError('Use an IPv4 address for this client/server setup')
        self.config['ip'] = ip
        self.save()
        self.write_config()
        return {'endpoint': f'{ip}:{self.config["login_port"]}', 'message': 'Advertised world, UCS and login addresses updated. Database stays local.'}

    def sql(self, args):
        self.ensure_db()
        query = args['query'].strip()
        if not query or len(query)>1000000: raise ValueError('Enter a SQL statement under 1 MB')
        if not args.get('write') and not re.match(r'^(SELECT|SHOW|DESCRIBE|DESC|EXPLAIN)\b', query, re.I): raise ValueError('Enable write mode to run modifying SQL')
        if not args.get('write'):
            # Server-enforced read-only transaction also blocks writes in trailing statements.
            if ';' in query.rstrip(';'): raise ValueError('Read mode accepts one statement at a time')
            query = 'START TRANSACTION READ ONLY; ' + query.rstrip(';') + '; ROLLBACK;'
        else:
            if self.server_running(): raise ValueError('Stop the server before running arbitrary write SQL')
            self.backup_database({})
        result = self.mysql(query, timeout=120)
        return {'output': result[:200000], 'truncated': len(result)>200000}

    def export_client(self, args, *, prepared=None):
        if self.profile == 'takp':
            import takp_client
            client = self._local_client(required=False)
            result = prepared if prepared is not None else self._export_client_data()
            if client:
                result = takp_client.install_export(self, client, result)
            else:
                result.update(local_client_synced=False, copied_files=0,
                              message='TAKP data ZIP exported with spells_us.txt and SkillCaps.txt. Import the full TAKP client to install them locally.')
                atomic_json(self.work / 'logs/client-data-sync.json', result)
            self.log(result['message'])
            return result
        from client_spells import require_export_ready, install_export
        client = self._local_client(required=False)
        require_export_ready(self.work, client)
        changes = self._client_data_changes(client) if client else None
        result = prepared if prepared is not None else self._export_client_data()
        if client:
            backup = install_export(self.work, client, lambda: self._apply_client_changes(client, changes))
            result.update(local_client_synced=True, copied_files=8, backup=backup,
                          message='All four client data files overwritten in the local client root and Resources folder. Originals saved in ' + backup + '.')
            if result['filter_applied']:
                result['message'] += ' Spell compatibility remains on: ' + str(result['spell_filter']['removed_rows']) + ' high IDs excluded. Latest full spell export retained for Restore.'
        else:
            result.update(local_client_synced=False, copied_files=0,
                          message='Client data ZIP generated. No local client is imported, so no local files were copied.')
        atomic_json(self.work / 'logs/client-data-sync.json', result)
        spire.record_export(self, result)
        self.log(result['message'])
        return result

    def _export_client_data(self):
        """Run the real database exporter, then apply the saved client policy."""
        if self.profile == 'takp': return takp_runtime.export_client_data(self)
        if self.profile == 'traditional': traditional_runtime.require_client_data(self)
        self.ensure_db()
        database_before = setup_workflow.export_fingerprint(self)
        if not (self.work/world_checkpoint.PENDING).exists():
            self.write_config()
        runtime = self.work / 'server'
        for name in CLIENT_FILES: (runtime / 'export' / name).unlink(missing_ok=True)
        self.run([runtime / 'bin/export_client_files'], cwd=runtime, timeout=600)
        for name in CLIENT_FILES:
            source = runtime / 'export' / name
            if source.is_symlink() or not source.is_file() or not source.stat().st_size:
                raise ValueError('Exporter did not create a regular nonempty file: ' + name)
        from managed_content import digest
        from client_spells import test_record, prepare_export
        record = test_record(self.work)
        if record and record['state'] not in ('applied', 'restored'):
            raise ValueError('Spell file update incomplete. Use Restore full spell files before exporting')
        filtering = record.get('state') == 'applied'
        compatibility = prepare_export(runtime / 'export/spells_us.txt') if filtering else None
        file_hashes = {name: digest(runtime / 'export' / name) for name in CLIENT_FILES}
        spell_report = {'filter_applied': filtering, 'sha256': file_hashes['spells_us.txt'],
                        'spell_filter': compatibility,
                        'message': 'ROF2 compatibility export; complete original retained.' if filtering else 'Full export; all spell rows retained.'}
        atomic_json(self.work / 'logs/client-spell-export.json', spell_report)
        target = self.work / 'exports' / ('client-data-' + time.strftime('%Y%m%d-%H%M%S') + '-' + secrets.token_hex(3) + '.zip')
        with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED) as z:
            for name in CLIENT_FILES:
                z.write(runtime / 'export' / name, name)
                z.write(runtime / 'export' / name, 'Resources/' + name)
            z.writestr('client-data-export.json', json.dumps({'filter_applied': filtering, 'sha256': file_hashes, 'spell_filter': compatibility}, indent=2)+'\n')
        database_after = setup_workflow.export_fingerprint(self)
        return {'file': str(target.relative_to(self.work)), 'files': list(CLIENT_FILES),
                'database_fingerprint': database_after if database_before == database_after else None,
                'filter_applied': filtering, 'sha256': file_hashes, 'spell_filter': compatibility}

    def files(self, args):
        root = self.work
        p = safe_path(root, args.get('path',''),True)
        if not p.is_dir(): raise ValueError('Select a folder')
        query = args.get('query', '')
        offset, limit = args.get('offset', 0), args.get('limit', 2000)
        if not isinstance(query, str) or len(query) > 256: raise ValueError('Search must be at most 256 characters')
        if type(offset) is not int or offset < 0: raise ValueError('Invalid file page offset')
        if type(limit) is not int or not 1 <= limit <= 2000: raise ValueError('Invalid file page size')
        query = query.strip().casefold()
        items=[]
        for entry in p.iterdir():
            if entry.is_symlink(): continue
            if entry.name in ('settings.json','mysql.cnf','mysql.sock','mysql.pid'): continue
            # Filter the whole directory before pagination, including names past
            # the former 2,000-entry cutoff. Never descend into subdirectories.
            if query not in entry.name.casefold(): continue
            try:
                items.append({'name':entry.name,'path':str(entry.relative_to(root)), 'directory':entry.is_dir(),'size':entry.stat().st_size if entry.is_file() else 0})
            except FileNotFoundError:
                continue  # A running process may rotate/remove a file while listing.
        items.sort(key=lambda x:(not x['directory'],x['name'].casefold(),x['name']))
        total = len(items)
        offset = min(offset, ((total - 1) // limit) * limit if total else 0)
        return {'path':str(p.relative_to(root)), 'items':items[offset:offset+limit],
                'total':total, 'offset':offset, 'limit':limit,
                'next_offset':offset+limit if offset+limit < total else None}

    def edit_file(self, args):
        if self.server_running(): raise ValueError('Stop the server before changing runtime files')
        if self.db and self.db.poll() is None and (args.get('path','').startswith('database') or args.get('destination','').startswith('database')):
            raise ValueError('Use database backup/restore to change MariaDB data')
        src=safe_path(self.work,args['path'],True)
        if not any(src.is_relative_to(self.work / x) for x in ('server','maps','sources','incoming','backups','exports')): raise ValueError('This location is managed by the app')
        dest=safe_path(self.work,args['destination'])
        for recovery in (client_connection.RECOVERY, custom_deployment.RECOVERY):
            protected = self.work / recovery
            if dest.is_relative_to(protected) or (args.get('action') == 'move' and (src.is_relative_to(protected) or protected.is_relative_to(src))):
                raise ValueError('Recovery originals and deployment records are protected. Use the matching Restore or recovery action.')
        if not any(dest.is_relative_to(self.work / x) for x in ('server','maps','incoming','backups','exports')): raise ValueError('Choose a server, maps, incoming, backups or exports destination')
        if dest.exists(): raise ValueError('Destination already exists; move it to a backup path first')
        if src==dest or dest.is_relative_to(src): raise ValueError('Invalid destination')
        dest.parent.mkdir(parents=True,exist_ok=True)
        if args.get('action')=='move': shutil.move(src,dest)
        elif src.is_dir(): shutil.copytree(src,dest)
        else: shutil.copy2(src,dest)
        return {'destination':str(dest.relative_to(self.work))}

    def export_logs(self,args):
        path=self.work/'exports'/('logs-'+time.strftime('%Y%m%d-%H%M%S')+'.zip')
        with zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED) as z:
            for root in (self.work/'logs', self.work/'server/logs'):
                for p in root.rglob('*') if root.exists() else []:
                    if p.is_file() and not p.is_symlink(): z.write(p,str(p.relative_to(self.work)))
            z.writestr('status.json',json.dumps(self.state(),indent=2))
            if self.config.get('database_imported'):
                try:
                    own=ferry_service.own_record(self,boat_trial.tables(self))
                    if own:
                        snapshot=ferry_service.bucket(self,ferry_service.namespace(own['manifest']['installation'])+'_state')
                        z.writestr('ferry-state.json',json.dumps(snapshot,indent=2))
                except (ValueError,OSError,KeyError) as error:
                    z.writestr('ferry-state-error.txt',str(error))
        return {'file':str(path.relative_to(self.work))}

    def logs(self,args):
        name=args.get('name','control.log')
        root=self.work/'server/logs' if name.startswith('server/') else self.work/'logs'
        p=safe_path(root,name.removeprefix('server/'))
        names=[p.name for p in (self.work/'logs').glob('*.log')]
        server_logs=self.work/'server/logs'
        if server_logs.exists(): names += ['server/'+str(p.relative_to(server_logs)) for p in server_logs.rglob('*.log') if not p.is_symlink()]
        if not p.exists(): return {'text':'No log output yet.'}
        with p.open('rb') as f:
            f.seek(max(0,p.stat().st_size-64000))
            text=f.read().decode(errors='replace')
        return {'text':text,'names':sorted(names)}

    def client_compatibility_record(self):
        try:
            return client_compatibility.source_record(self)
        except (OSError, ValueError, TypeError):
            return None  # Old/unsupported source remains unknown, never guessed.

    def state(self):
        if self.current_job and self.current_job['operation'] == 'client_dll_download':
            self.current_job['progress'] = client_toolchain.progress(self)
        source=self.work/'sources/current/trasc-source.json'
        config={k:v for k,v in self.config.items() if 'password' not in k and 'key' not in k}
        traditional=traditional_content.status(self) if self.profile=='traditional' else None
        takp=takp_runtime.status(self) if self.profile=='takp' else None
        client=self.client_status()
        if client_identity.alternate(self):
            client['ui'] = {'supported': False, 'imported': False, 'skins': [], 'characters': [],
                            'message': 'This client uses its own interface files.'}
        else:
            client['ui'] = client_ui.status(self)
        return {'version':VERSION,'profile':self.profile,'instance':self.instance,'client_kind':self.client_kind,
            'world_update':world_update.status(self),'initial':initial_world.status(self),
            'client_identity':client_identity.summary(self),'matched_install_available':matched_release.eligible(self),
            'setup':setup_workflow.status(self),'traditional':traditional,'takp':takp,'settings':config,'source':json.loads(source.read_text()) if source.exists() else None,
            'runtime_ready':True,'database_running':bool(self.db and self.db.poll() is None),'database_imported':self.config['database_imported'],
            'maps_ready':takp['maps_ready'] if takp else (self.work/'maps/base').is_dir(),'binaries_ready':takp['build']['deployed_valid'] if takp else all((self.work/'server/bin'/x).exists() for x in BINARIES),
            'build_ready':takp['build']['staged_valid'] if takp else (traditional['build']['staged_valid'] if traditional else (self.work/'server/bin.staged/build-info.json').exists()), 'rollback_ready':takp['deployment']['rollback_allowed'] if takp else (self.work/'server/bin.previous').exists(),
            'processes':{name:{'pid':p.pid,'running':p.poll() is None,'exit':p.poll()} for name,p in self.processes.items()},
            'jobs':self.jobs,'free_bytes':shutil.disk_usage(self.work).free,'running':self.server_running(),
            'nektulos':self.nektulos_status(), 'client':client,
            'source_update':source_updates.status(self),
            'custom_deployment_recovery_error':getattr(self, 'custom_deployment_recovery_error', '') if self.profile == 'custom' else ''}

    def dispatch(self,op,args):
        if args.get('__profile', self.profile) != self.profile:
            raise ValueError('World profile changed. Refresh before continuing.')
        client_identity.guard_operation(self, op)
        if op not in ('state','logs','stop') and (self.work / world_checkpoint.PENDING).exists():
            raise ValueError('World update in progress or awaiting recovery. Restart the runtime if interrupted.')
        if op == 'initial_world':
            return initial_world.run(self,args)
        if op == 'initial_pause':
            return initial_world.pause(self,args)
        if op == 'world_update':
            return world_update.update(self, args)
        if op == 'world_restore':
            return world_update.restore(self, args)
        if op.startswith('template_input'):
            return template_inputs.dispatch(self, op, args)
        if op == 'offline_verify_build':
            import offline_build
            return offline_build.clean_build(self, args)
        if op == 'offline_build_status':
            import offline_build
            return offline_build.status(self)
        if op == 'client_identity_status':
            return client_identity.inspect(self)
        if op.startswith('setup_'):
            methods = {'setup_scan':setup_workflow.scan, 'setup_plan':setup_workflow.preview, 'setup_run':setup_workflow.run, 'setup_pause':setup_workflow.pause, 'setup_confirm':setup_workflow.confirm_device}
            if op == 'setup_status': return setup_workflow.status(self)
            if op not in methods: raise ValueError('Unknown setup operation')
            return methods[op](self,args)
        if op == 'matched_release_preview': return matched_release.preview(self, args)
        if op == 'matched_release_apply': return matched_release.apply(self, args)
        if self.profile == 'custom' and op in ('start', 'deploy', 'deploy_update', 'import_source', 'source_update_apply'):
            custom_deployment.recover(self)
            self.custom_deployment_recovery_error = ''
        if op == 'custom_deployment_recover':
            custom_deployment.require_custom(self)
            custom_deployment.require_stopped(self)
            result = custom_deployment.recover(self)
            self.custom_deployment_recovery_error = ''
            return dict(result, profile=self.profile, message='Custom content recovery completed; scan again before making further changes.')
        if op == 'companion_move':
            return self.companion.move(self, args)
        if op == 'companion_status':
            return self.companion.status(self, args)
        if op == 'opcode_scan':
            return opcode_support.scan(self, args)
        if op in ('opcode_apply', 'opcode_restore'):
            mutate = opcode_repair.apply if op == 'opcode_apply' else opcode_repair.restore
            message = mutate(self, args)
            # The durable transaction already committed. Discard any late
            # cancel before retrieving the updated, read-only comparison.
            self.cancel.clear()
            return dict(opcode_support.scan(self), message=message)
        if op.startswith('quest_sync_'):
            methods = {'status': quest_sync.status, 'scan': quest_sync.scan, 'files': quest_sync.files,
                       'diff': quest_sync.diff, 'apply': quest_sync.apply}
            method = methods.get(op.removeprefix('quest_sync_'))
            if method is None: raise ValueError('Unknown quest synchronization operation')
            return method(self, args)
        if op.startswith('lon_data_'):
            methods = {'status': lon_data.status, 'scan': lon_data.scan, 'files': lon_data.files,
                       'apply': lon_data.apply, 'verify': lon_data.verify}
            method = methods.get(op.removeprefix('lon_data_'))
            if method is None: raise ValueError('Unknown Legends of Norrath operation')
            return method(self, args)
        if (self.work / 'sources/.import-transaction').exists():
            offline_sources.recover_import(self)
        if (self.work / 'run/source-update.json').exists() and op in ('import_source', 'source_update_preview', 'source_update_apply', 'build', 'build_update', 'offline_verify_build', 'deploy', 'deploy_update', 'start'):
            source_updates.recover(self)
        if op in ('takp_skeleton_status', 'set_takp_skeletons') and self.profile != 'takp':
            raise ValueError('Skeleton alternatives belong to TAKP World')
        if self.profile in ('traditional', 'takp'):
            if op.startswith(('boat_trial_', 'ferry_', 'client_dll_', 'client_addons_')) or op in ('fix_nektulos','revert_nektulos','apply_spell_test','restore_spell_test'):
                raise ValueError('This repair or addon belongs to TRASC Custom')
        if self.profile == 'takp' and op.startswith('spire_'):
            raise ValueError('Spire content editing currently supports the Custom and Traditional schemas')
        if self.profile == 'takp' and op in ('player_export', 'player_preview', 'player_restore'):
            raise ValueError('Use a full TAKP database or session backup to preserve its login accounts and playerbots')
        if op == 'import_content': return takp_runtime.import_content(self,args) if self.profile == 'takp' else traditional_content.install(self,args)
        if op == 'takp_setup': return takp_runtime.setup(self,args)
        if op == 'takp_initialize_database': return takp_runtime.initialize_database(self,args)
        if op == 'takp_create_account': return takp_runtime.create_account(self,args)
        if op == 'takp_status':
            if self.profile != 'takp': raise ValueError('This operation belongs to TAKP World')
            return takp_runtime.status(self)
        if op == 'traditional_status': return traditional_content.status(self)
        if op in ('era_status', 'era_preview', 'era_apply', 'era_restore'):
            return era_rules.dispatch(self,op,args)
        if op.startswith('bots_'):
            return bots.dispatch(self,op,args)
        if op=='ferry_diagnostics':return ferry_service.diagnostics(self,args)
        if op == 'client_spellbook_status': return client_launch_compatibility.status(self, args)
        if op == 'client_spellbook_preflight': return client_launch_compatibility.preflight(self, args)
        if op in ('client_spellbook_apply', 'client_spellbook_restore'):
            requirements = client_compatibility.requirements(self)
            if op == 'client_spellbook_apply' and requirements.get('known_deployed') and requirements.get('required_spellbook_slots') == 720:
                raise ValueError('The verified deployed server uses a 720-slot spellbook. Deploy the matching updated server before applying the 1,440-slot client patch.')
            result = client_spellbook.mutate(self, op, args)
            return client_launch_compatibility.decorate(self, result)
        if op == 'client_connection_status': return client_connection.status(self, args)
        if op in client_connection.MUTATIONS: return client_connection.mutate(self, op, args)
        if op in ('boat_trial_status','boat_trial_preview','boat_trial_apply'):
            return boat_trial.dispatch(self,op,args)
        if op in ('ferry_service_status','ferry_service_preview','ferry_service_apply'):
            return ferry_service.dispatch(self,op,args)
        if op in ('spire_catalog','spire_search','spire_detail','spire_preview','spire_apply','spire_history','spire_merchant_draft'):
            return spire.dispatch(self,op,args)
        methods={'client_settings':lambda a:client_settings.inspect(self,a),'client_settings_save':lambda a:client_settings.save(self,a),
            'client_addons_scan':lambda a:client_addons.scan(self,a),
            'client_addons_lock':lambda a:client_addons.set_lock(self,a),'client_addons_copy':lambda a:client_addons.copy_files(self,a),
            'client_dll_status':lambda a:client_dll.compiler_status(self,a),
            'client_dll_sdk':lambda a:client_dll.import_sdk(self,a),
            'client_dll_download_info':lambda a:client_toolchain.download_info(self,a),
            'client_dll_download':lambda a:client_toolchain.download(self,a),
            'client_dll_deploy':lambda a:client_dll.deploy_dll(self,a),
            'takp_skeleton_status':lambda a:self.takp_skeleton_status(a),
            'set_takp_skeletons':lambda a:self.set_takp_skeletons(a),
            'update_checklist_scan':lambda a:update_checklist.scan(self,a),
            'source_update_status':lambda a:source_updates.status(self),
            'source_update_preview':self.source_update_preview,'source_update_apply':self.source_update_apply,
            'build_update':self.build_update,'deploy_update':self.deploy_update,
            'player_export':lambda a:player_data.export_players(self,a),'player_preview':lambda a:player_data.preview_players(self,a),
            'player_restore':self.restore_player_data,
            'offline_source_prepare':lambda a:offline_sources.prepare_existing(self,a,online=True),
            'offline_source_dependency':lambda a:offline_sources.prepare_existing(self,a,online=False),
            'offline_source_export':lambda a:offline_sources.export_source(self,a),
            'import_source':self.import_source,'import_maps':self.import_maps,'import_database':self.import_database,
            'build':self.build,'deploy':self.deploy,'rollback':self.rollback,'start':self.start,'stop':self.stop,
            'backup_database':self.backup_database,'restore_database':self.restore_database,'export_client':self.export_client,
            'gameplay':self.gameplay,'save_gameplay':self.save_gameplay,'network':self.network,'sql':self.sql,
            'prepare_session_backup':self.prepare_session_backup,
            'fix_nektulos':self.fix_nektulos,'revert_nektulos':self.revert_nektulos,
            'import_client_zip':self.import_client_zip,
            'import_client_ui':lambda a:client_ui.install(self,a),
            'activate_client_ui':lambda a:client_ui.activate(self,a),
            'restore_client_ui':lambda a:client_ui.restore_settings(self,a),
            'prepare_client':self.prepare_client,
            'apply_spell_test':self.apply_spell_test,'restore_spell_test':self.restore_spell_test,
            'files':self.files,'edit_file':self.edit_file,'export_logs':self.export_logs,'logs':self.logs,
            'databases':lambda a:{'candidates':self.database_candidates()},'state':lambda a:self.state()}
        if op not in methods: raise ValueError('Unknown operation')
        return methods[op](args)


def serve(work, port, token, profile='custom', **template):
    engine=Engine(work, profile, **template)
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args): pass
        def do_POST(self):
            if not hmac.compare_digest(self.headers.get('Authorization',''), 'Bearer '+token):
                self.send_error(403); return
            try:
                size=int(self.headers.get('Content-Length','0'))
                if size<0 or size>1100000: raise ValueError('Request too large')
                data=json.loads(self.rfile.read(size))
                op,args=data['operation'],data.get('args',{})
                if op=='exit':
                    engine.cancel.set()
                    threading.Thread(target=server.shutdown,daemon=True).start()
                    result={'message':'Stopping all processes and database'}
                elif op=='cancel': engine.cancel.set(); result={'message':'Cancellation requested'}
                elif op in ('state','initial_pause','template_inputs_status','offline_build_status','client_identity_status','companion_status','companion_move','setup_status','setup_pause','setup_confirm','files','logs','databases','client_dll_status','client_dll_download_info','ferry_diagnostics','traditional_status','takp_status','era_status','bots_status','bots_characters','bots_roster','source_update_status','takp_skeleton_status','client_connection_status','client_spellbook_status','client_spellbook_preflight','quest_sync_status','quest_sync_files','quest_sync_diff','lon_data_status','lon_data_files'): result=engine.dispatch(op,args)
                else: result=engine.enqueue(op,args)
                payload=json.dumps({'ok':True,'result':result}).encode()
            except Exception as e:
                payload=json.dumps({'ok':False,'error':str(e)}).encode()
            self.send_response(200)
            self.send_header('Content-Type','application/json')
            self.send_header('Content-Length',str(len(payload)))
            self.end_headers(); self.wfile.write(payload)
    server=ThreadingHTTPServer(('127.0.0.1',port),Handler)
    def shutdown(sig,frame):
        threading.Thread(target=server.shutdown,daemon=True).start()
    signal.signal(signal.SIGTERM,shutdown)
    signal.signal(signal.SIGINT,shutdown)
    try: server.serve_forever()
    finally: engine.shutdown(); server.server_close()


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--work',default='/work')
    parser.add_argument('--port',type=int,default=18775)
    parser.add_argument('--token-file',required=True)
    parser.add_argument('--profile',choices=('custom','traditional','takp'),default='custom')
    parser.add_argument('--instance', choices=('world1', 'world2', 'world3'))
    parser.add_argument('--client-kind', choices=('rof2', 'takp', 'hailstone', 'tob'))
    parser.add_argument('--source-repo')
    parser.add_argument('--source-ref')
    parser.add_argument('--template-requirements')
    a=parser.parse_args()
    serve(a.work, a.port, Path(a.token_file).read_text().strip(), a.profile,
          instance=a.instance, client_kind=a.client_kind, source_repo=a.source_repo, source_ref=a.source_ref, template_requirements=a.template_requirements)
