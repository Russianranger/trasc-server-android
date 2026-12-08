"""Single-use, whole-slot requests. Only the running zone can change game items."""
from collections import deque
import contextlib
import os
from pathlib import Path
import re
import secrets
import stat
import tempfile
import time

from companion_items import ROF2, Panels, _location

SUPPORTED = ('custom', 'traditional')
SETUP = 'Stop the server. In Updates & builds, build and deploy once to enable Move.'
STALE = 'Inventory changed. Select the item again.'
SESSION = 'World or character changed. Refresh your bags.'
UNCERTAIN = 'Move unconfirmed. Check both slots in EQ before trying again.'
MESSAGES = {
    'expired': 'Move expired. Refresh and check the slots.',
    'session': SESSION,
    'busy': 'Finish your current action or trade in EQ first.',
    'cursor': 'Put down the item on your EQ cursor first.',
    'invalid': 'These slots cannot be swapped.',
    'stale': STALE,
    'fit': 'An item does not fit its new slot.',
    'attune': 'Equip this item in EQ to confirm attunement.',
    'rejected': 'EQ declined the move. Check the game messages.',
    'uncertain': UNCERTAIN,
}


def launch_environment(engine, deployed):
    """Only the supervised zone workers inherit this private, per-launch directory."""
    env = os.environ.copy()
    env.pop('TRASC_MOVE_DIR', None)
    engine.move_dir = None
    if engine.profile not in SUPPORTED:
        return env
    try:
        root = engine.work / 'run'
        if root.is_symlink() or not root.is_dir() or not deployed(engine):
            return env
        # Old requests must never be picked up by a new server, even after a crash.
        directory = Path(tempfile.mkdtemp(prefix='moves-', dir=root))
        engine.move_dir = directory
        env['TRASC_MOVE_DIR'] = str(directory)
    except (OSError, ValueError, TypeError, KeyError):
        # Existing worlds must always remain playable without the optional bridge.
        engine.log('Move unavailable. Verify the deployed server in Updates & builds.')
    return env


def shutdown(engine):
    # Only this server's own private files may be removed, and only after all
    # supervised workers have stopped. Never reuse this directory on restart.
    directory = getattr(engine, 'move_dir', None)
    engine.move_dir = None
    if (directory is None or directory.parent != engine.work / 'run'
            or directory.parent.is_symlink() or directory.is_symlink()
            or not re.fullmatch('moves-[a-z0-9_]{8}', directory.name)):
        return
    with contextlib.suppress(OSError):
        for entry in directory.iterdir():
            if re.fullmatch(r'\d+\.(?:req|processing|[a-f0-9]{32}\.(?:used|result(?:\.tmp)?))', entry.name):
                entry.unlink()
        directory.rmdir()


def _endpoint(slot, rows):
    kind, parent, index, _ = _location(ROF2, slot)
    parent_id = 0
    if kind == 'bag':
        bag = rows.get(parent)
        if not bag or not 0 <= index < bag['bag_slots']:
            raise ValueError('Choose a slot in an existing bag.')
        parent_id = bag['id']
    item = rows.get(slot, {})
    return slot, item.get('id', 0), item.get('charges', 0), parent_id


def _result(path, nonce):
    # Never block on a FIFO, consume a link or display strings from a file.
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return None
    with os.fdopen(fd, 'rb') as stream:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            return 'uncertain'
        fields = stream.read(129).split()
    if len(fields) != 3 or fields[:2] != [b'TRASC1', nonce.encode()]:
        return 'uncertain'
    return fields[2].decode('ascii', 'replace')


def _exchange(directory, character_id, zone_id, src, dst, current):
    nonce = secrets.token_hex(16)
    tmp = directory / (nonce + '.tmp')
    req = directory / f'{character_id}.req'
    reply = directory / f'{character_id}.{nonce}.result'
    end = time.monotonic() + 3.0
    fields = ('TRASC1', nonce, int(time.time()*1000) + 2800, character_id, zone_id,
              *src[:3], *dst[:3], src[3], dst[3])
    if (directory.is_symlink() or not directory.is_dir() or req.exists() or req.is_symlink()
            or (directory / f'{character_id}.processing').exists()):
        return 'busy'
    with tmp.open('x', encoding='ascii') as f:
        f.write(' '.join(str(v) for v in fields)+'\n')
    try:
        if not current():
            return 'session'
        # One lock per local world. Publish the complete line with a single rename.
        tmp.replace(req)
        while time.monotonic() < end:
            result = _result(reply, nonce)
            if result is not None:
                return result
            if not current():
                return 'uncertain'
            time.sleep(.055)
        return 'uncertain'
    finally:
        for path in (tmp, req, reply):
            with contextlib.suppress(OSError):
                path.unlink()


class Session:
    """Owned by Companion under its session lock. Never replay a timed-out swap."""
    def __init__(self):
        self.token = secrets.token_hex(16)
        self.seen = deque(maxlen=128)

    def describe(self, engine):
        if engine.profile not in SUPPORTED:
            return {}
        info = dict(move_supported=True, move_session=self.token)
        if not getattr(engine, 'move_dir', None):
            info['move_detail'] = SETUP
        return info

    def execute(self, engine, args, player_id, event, current):
        directory = getattr(engine, 'move_dir', None)
        if engine.profile not in SUPPORTED or not directory:
            return SETUP
        if (args.get('profile') != engine.profile or args.get('character') != event[2]
                or args.get('move_session') != self.token or not current()):
            return SESSION
        key = args.get('request_id')
        if not isinstance(key, str) or not re.fullmatch('[a-f0-9]{32}', key) or key in self.seen:
            return UNCERTAIN
        self.seen.append(key)
        a, b = args.get('from_slot'), args.get('to_slot')
        if (type(a) is not int or type(b) is not int or a == b or
                any(k in args for k in ('quantity', 'count', 'number_in_stack', 'amount'))):
            return MESSAGES['invalid']
        before = Panels().read(engine, 'inventory', player_id, time.monotonic())
        if not before.get('inventory_key') or before['inventory_key'] != args.get('inventory_key'):
            return STALE
        rows = {item['slot']: item for item in before['inventory']}
        try:
            src, dst = _endpoint(a, rows), _endpoint(b, rows)
        except ValueError:
            return MESSAGES['invalid']
        if not src[1] or (dst[3] and rows[a]['bag_slots']) or (src[3] and rows.get(b, {}).get('bag_slots')):
            return MESSAGES['invalid']
        # Resolve both slots from the fresh query. No user-supplied item, charge
        # count, character ID or zone is ever passed through to the server.
        result = _exchange(directory, player_id, event[4], src, dst, current)
        if result != 'ok':
            return MESSAGES.get(result, UNCERTAIN)
        if not current():
            return UNCERTAIN
        after = Panels().read(engine, 'inventory', player_id, time.monotonic())
        if 'inventory' not in after or not current():
            return UNCERTAIN
        saved = {i['slot']: (i['id'], i['charges']) for i in after['inventory']}
        if saved.get(a, (0, 0)) != dst[1:3] or saved.get(b, (0, 0)) != src[1:3]:
            return UNCERTAIN
        return 'Swapped items.' if dst[1] else ('Moved full stack.' if rows[a]['count'] > 1 else 'Moved item.')
