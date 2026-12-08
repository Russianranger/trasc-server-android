"""Second display status and session validation. No timer, SQL or map parsing until the display asks."""
import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat
import subprocess
import threading
import time

from managed_content import client_file
from companion_items import Panels
import companion_move


# All three pinned servers log the character and short zone name on EnterWorld.
# World.log is rotated before each launch. A DB "last login" alone cannot tell
# who is in the game or whether someone is still at character selection.
_ENTRY = re.compile(rb'\(([A-Za-z][A-Za-z0-9_]{0,63})\) \[Zoning (?:from character select|to)\] '
                    rb'\[([A-Za-z0-9_]{1,64})\] \(Zone ID \[(\d{1,8}):?\]', re.I)
_EXIT = re.compile(rb'Online status .*? status \[(?:Offline|CharSelect|Disconnected)\]', re.I)
_RECORD = re.compile(rb'^\s*(?:World\s*\|[ A-Za-z0-9_-]{1,36}\||\[[^\]]+\] \[World\] \[[ A-Za-z0-9_-]{1,36}\])\s*', re.I)
_NUM = rb'([+-]?\d{1,8}(?:\.\d{1,8})?)'
_LOC = re.compile(rb'^\[[^\]\r\n]{1,48}\] Your Location is\s*' +
                  rb'\s*,\s*'.join([_NUM] * 3) + rb'\s*\.?\s*$', re.I)
MAX_LINES, MAX_LABELS = 18000, 800
MAX_BYTES = 8 * 1024 * 1024
DB_INTERVAL = 15.0
MAP_INTERVAL = 45.0


def _open(path):
    # O_NONBLOCK also makes opening a misplaced FIFO safe. Reject special files
    # before reading anything. Parent directories are checked by the caller.
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError('A regular file is required.')
        return os.fdopen(fd, 'rb')
    except BaseException:
        os.close(fd)
        raise


def _world_event(work):
    root = work / 'logs'
    if root.is_symlink():
        return None
    with _open(root / 'world.log') as f:
        info = os.fstat(f.fileno())
        start = max(0, info.st_size - 256 * 1024)
        f.seek(start)
        data = f.read(256 * 1024)
    # Only complete server records count. Inspect newest first, and never
    # expose unrelated world log contents (including authentication output).
    end = data.rfind(b'\n')
    while end > 0:
        pos = data.rfind(b'\n', 0, end) + 1
        if not pos and start:
            break
        line = data[pos:end]
        header = _RECORD.match(line)
        if header:
            body = line[header.end():]
            if _EXIT.search(body):
                return None
            entry = _ENTRY.search(body)
            if entry:
                name, short, number = entry.groups()
                return (info.st_ino, start + pos, name.decode(), short.decode().lower(), int(number))
        end = pos - 1
    return None


def _number(value):
    result = float(value)
    if not math.isfinite(result) or abs(result) > 10000000:
        raise ValueError('Invalid coordinate.')
    return round(result, 3)


def _player(engine, event):
    _, _, character, zone, zone_id = event
    # This is the original class (m_pp.class_). Triptych stores extra classes
    # separately in the GestaltClasses bucket. Never sort that bit mask.
    deleted = 'c.is_deleted=0' if engine.profile == 'takp' else 'c.deleted_at IS NULL'
    query = (
        "SELECT JSON_OBJECT('id',c.id,'name',c.name,'class',c.`class`,'level',c.`level`,"
        "'zone_id',c.zone_id,'x',c.x,'y',c.y,'z',c.z,'heading',c.heading,'saved',c.last_login,"
        "'long_name',(SELECT z.long_name FROM zone z WHERE z.zoneidnumber=" + str(zone_id) +
        " AND z.short_name=CONVERT(X'" + zone.encode().hex() + "' USING utf8mb4) LIMIT 1)) "
        "FROM character_data c WHERE c.name=CONVERT(X'" + character.encode().hex() +
        "' USING utf8mb4) AND " + deleted + " LIMIT 2;")
    rows = engine.mysql(query, timeout=2).splitlines()[1:]
    if len(rows) != 1:
        return {}
    row = json.loads(rows[0])
    if row['name'].casefold() != character.casefold():
        return {}
    result = {'_character_id': int(row.get('id') or 0)}
    if 1 <= int(row['class']) <= 16:
        result['class_id'] = int(row['class'])
    if 1 <= int(row['level']) <= 255:
        result['level'] = int(row['level'])
    if isinstance(row.get('long_name'), str) and row['long_name'].strip():
        result['zone_name'] = row['long_name'][:96]
    # A destination zone can appear in World.log before the SQL save for
    # that zone. Never draw coordinates from the previous zone on the new one.
    if int(row['zone_id']) == zone_id:
        result.update({key:_number(row[key]) for key in ('x','y','z')})
        if row.get('heading') is not None:
            result['heading'] = _number(row['heading']) % 512
        result.update(position_source='save', saved=int(row.get('saved') or 0))
    return result


def _map_files(client, zone):
    root = client_file(client, 'maps')
    if not root.is_dir():
        return []
    candidates = []
    # Each installed pack is independent. Choose one complete set for this
    # zone, never combine differently authored layers across map packs.
    folders = [root]
    with os.scandir(root) as entries:
        for i, item in enumerate(entries):
            if i >= 12000 or len(folders) > 32:
                break
            if item.is_dir(follow_symlinks=False):
                folders.append(Path(item.path))
    for folder in folders:
        files = {}
        with os.scandir(folder) as entries:
            for i, item in enumerate(entries):
                if i >= 12000:
                    break
                lower = item.name.casefold()
                if not lower.startswith(zone):
                    continue
                if lower == zone + '.txt':
                    layer = 0
                elif lower in (zone + '_1.txt', zone + '_2.txt', zone + '_3.txt'):
                    layer = int(lower[-5])
                else:
                    continue
                if not item.is_file(follow_symlinks=False):
                    continue
                info = item.stat(follow_symlinks=False)
                if not info.st_size:
                    continue
                if layer in files:
                    files.clear()
                    break
                files[layer] = (Path(item.path), info.st_size, info.st_mtime_ns, info.st_ino)
        if files:
            score = (0 in files, len(files), sum(min(f[1], MAX_BYTES) for f in files.values()),
                     folder == root, folder.name.casefold())
            candidates.append((score, sorted(files.items())))
    return max(candidates, key=lambda item:item[0])[1] if candidates else []


def _map_data(files, key):
    lines, labels = [], []
    remaining, truncated = MAX_BYTES, False
    for _, (path, _, _, _) in files:
        if path.parent.is_symlink() or path.parent.parent.is_symlink():
            raise ValueError('Linked map directories are unsupported.')
        with _open(path) as f:
            while remaining > 0:
                raw = f.readline(2048)
                if not raw:
                    break
                remaining -= len(raw)
                if len(raw) == 2048 and not raw.endswith(b'\n'):
                    truncated = True
                    break
                line = raw.removeprefix(b'\xef\xbb\xbf').strip()
                if not line or line[:1].upper() not in (b'L', b'P'):
                    continue
                try:
                    if line[:1].upper() == b'L':
                        if len(lines) >= MAX_LINES:
                            truncated = True
                            continue
                        parts = line[1:].split(b',')
                        if len(parts) != 9:
                            continue
                        rgb = [min(255, max(0, int(channel))) for channel in parts[6:]]
                        lines.append([_number(x) for x in parts[:6]] + rgb)
                    else:
                        if len(labels) >= MAX_LABELS:
                            truncated = True
                            continue
                        parts = line[1:].split(b',', 7)
                        if len(parts) != 8:
                            continue
                        try:
                            name = parts[-1].decode('utf-8')
                        except UnicodeDecodeError:
                            name = parts[-1].decode('cp1252', 'replace')
                        name = ' '.join(name.replace('_',' ').split())[:80]
                        if name:
                            labels.append([_number(x) for x in parts[:3]] + [name])
                except (ValueError, OverflowError):
                    continue
    return dict(key=key, folder=files[0][1][0].parent.name[:80], layers=[n for n,_ in files],
                lines=lines, labels=labels, truncated=truncated or remaining <= 0)


class Companion:
    """One bounded, on-demand session cache per Engine. No jobs or threads."""
    def __init__(self):
        self.lock = threading.Lock()
        self.session = None
        self.world_stamp = self.event = None

    def _event(self, engine, world):
        root = engine.work / 'logs'
        if root.is_symlink():
            return None
        info = (root / 'world.log').lstat()
        stamp = (world, info.st_ino, info.st_size, info.st_mtime_ns)
        if self.world_stamp != stamp:
            self.event = _world_event(engine.work)
            self.world_stamp = stamp
        return self.event

    def _reset(self, session):
        self.session = session
        self.db_check = self.map_check = self.log_check = self.client_check = 0
        self.player = {}
        self.panels = Panels()
        self.moves = companion_move.Session()
        self.files = []
        self.map_key = self.map_note = ''
        self.loc = None
        self.log_dir = self.log_file = None
        self.log_cursor = None
        self.client = None

    def _location(self, client, character, now):
        # EQ /loc chat lines are Y, X, Z. Ignore everything logged before
        # this zone visit, even same-name characters from older installations.
        newly_created = False
        if now >= self.log_check:
            newly_created = self.log_check != 0 and self.log_file is None
            self.log_check = now + 15
            self.log_dir = client_file(client, 'logs')
            folder = self.log_dir if self.log_dir.is_dir() else client
            prefix = 'eqlog_' + character.casefold() + '_'
            selected = None
            with os.scandir(folder) as entries:
                for i,item in enumerate(entries):
                    if i >= 12000:
                        break
                    name = item.name.casefold()
                    if (name.startswith(prefix) and name.endswith('.txt')
                            and item.is_file(follow_symlinks=False)):
                        info = item.stat(follow_symlinks=False)
                        if not selected or info.st_mtime_ns > selected[0]:
                            selected = (info.st_mtime_ns, Path(item.path))
            self.log_file = selected[1] if selected else None
            if not selected:
                self.log_check = now + 5
        path = self.log_file
        if not path or path.parent.is_symlink():
            return
        with _open(path) as f:
            info = os.fstat(f.fileno())
            if newly_created:
                self.log_cursor = (info.st_ino, 0)
            mark = self.log_cursor
            if not mark or mark[0] != info.st_ino or mark[1] > info.st_size:
                self.log_cursor = (info.st_ino, info.st_size)
                self.loc = None
                return
            if mark[1] == info.st_size:
                return
            f.seek(max(mark[1], info.st_size - 32768))
            data = f.read(32768)
            self.log_cursor = (info.st_ino, f.tell())
        for line in data.splitlines():
            if re.match(rb'^\[[^\]]{1,48}\] You have entered ', line):
                self.loc = None
            match = _LOC.fullmatch(line)
            if match:
                y, x, z = map(_number, match.groups())
                self.loc = dict(x=x, y=y, z=z, saved=int(info.st_mtime), position_source='loc')

    def _map(self, result, client, previous, now):
        if now >= self.map_check:
            self.files = _map_files(client, result['zone'])
            key = hashlib.sha256(repr((result['profile'],result['zone'],self.files)).encode()).hexdigest()[:24]
            if key != self.map_key:
                self.map_note = ''
            self.map_key = key
            self.map_check = now + MAP_INTERVAL
        if not self.files:
            result['map_detail'] = 'No client map for this zone. Check the maps folder in the installed game.'
            return
        if previous != self.map_key:
            drawing = _map_data(self.files, self.map_key)
            if not drawing['lines'] and not drawing['labels']:
                self.files = []
                self.map_check = 0
                result['map_detail'] = 'No readable map lines or labels were found for this zone.'
                return
            result['map'] = drawing
            self.map_note = 'Large map. Showing a limited set of lines and labels.' if drawing['truncated'] else ''
        result['map_key'] = self.map_key
        if self.map_note:
            result['map_detail'] = self.map_note

    def move(self, engine, args):
        if not self.lock.acquire(blocking=False):
            return dict(message='Inventory is refreshing. Try again.')
        try:
            if not self.session or not self.player.get('_character_id'):
                return dict(message=companion_move.SESSION)
            world, event = self.session
            launcher = engine.processes.get('eqlaunch')

            def current():
                return (not getattr(engine, 'stopping', False)
                        and launcher and launcher is engine.processes.get('eqlaunch') and launcher.poll() is None
                        and world is engine.processes.get('world') and world.poll() is None
                        and self._event(engine, world) == event)

            message = self.moves.execute(engine, args, self.player['_character_id'], event, current)
            return dict(message=message)
        except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired):
            return dict(message=companion_move.UNCERTAIN)
        finally:
            if self.session:
                self.panels.cache.pop('inventory', None)
            self.lock.release()

    def status(self, engine, args):
        if args.get('__profile', engine.profile) != engine.profile:
            raise ValueError('The active world changed.')
        result = dict(profile=engine.profile)
        with self.lock:
            world = engine.processes.get('world')
            if not world or world.poll() is not None:
                self.session = None
                return dict(result, detail='Start the local server and enter the world.')
            try:
                event = self._event(engine, world)
            except (OSError, ValueError):
                event = None
            if event is None:
                self.session = None
                return dict(result, detail='Waiting for your character to enter a zone.')
            session = (world, event)
            if session != self.session:
                self._reset(session)
            now = time.monotonic()
            _, _, name, zone, _ = event
            result.update(character=name, zone=zone, zone_name=zone)
            if now >= self.db_check and engine.db and engine.db.poll() is None:
                try:
                    self.player = _player(engine, event)
                except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.TimeoutExpired):
                    self.player = {}
                self.db_check = now + (DB_INTERVAL if 'x' in self.player else 5)
            result.update(self.player)
            character_id = result.pop('_character_id', None)
            panel = args.get('panel')
            if panel in ('inventory', 'spells'):
                result.update(self.panels.read(engine, panel, character_id, now))
                if panel == 'inventory' and result.get('inventory_key'):
                    result.update(self.moves.describe(engine))
                # Reject a character change or logout while the query was in flight.
                try:
                    current = self._event(engine, world)
                except (OSError, ValueError):
                    current = None
                if event != current:
                    self.session = None
                    return dict(profile=engine.profile, panel_detail='Waiting for a new world session.')
            elif args.get('map') is True:
                try:
                    if now >= self.client_check:
                        self.client = engine._local_client(False)
                        self.client_check = now + (MAP_INTERVAL if self.client else 5)
                    client = self.client
                    if not client or client.is_symlink() or client.parent.is_symlink():
                        raise ValueError('No local game.')
                    try:
                        self._location(client, name, now)
                    except (OSError, ValueError):
                        self.loc = None
                    if self.loc and self.loc['saved'] >= result.get('saved', 0):
                        result.pop('heading', None)
                        result.update(self.loc)
                    self._map(result, client, args.get('map_key'), now)
                except (ValueError, OSError):
                    result['map_detail'] = 'Client map unavailable. Check your installed game files.'
            saved = result.pop('saved', None)
            if saved and saved <= time.time():
                result['age_seconds'] = int(time.time() - saved)
            if 'x' not in result:
                result['detail'] = 'Waiting for a saved position in this zone.'
            if world is not engine.processes.get('world') or world.poll() is not None:
                return dict(profile=engine.profile, detail='Waiting for the local world.')
            return result
