"""Qualify the optional in-zone inventory adapter and its deployed binary."""
import hashlib
import json
import os
from pathlib import Path
import secrets

SOURCE = 'zone/client_process.cpp'
HEADER = 'zone/trasc_inventory_move.h'
BUNDLED = Path(__file__).with_name('trasc_inventory_move.h')
# Canonical LF hashes of the movement paths from the reviewed Custom (8dd1cd0)
# and Traditional (4aceae1) sources. Only Custom's packet file also has a
# known launcher ferry transformation. Neither server uses a new packet opcode.
GUARDS = {
    'custom': {
        SOURCE: '651b79fa17afe3424d59aa68ddea9d00068c164fa7d8c8dcd979f2551f364e38',
        'zone/client_packet.cpp': 'c1b94fce0aa4a84f16392d6aaa2e69d193107fcd70f933d1521ad85b83e41443',
        'zone/inventory.cpp': 'e8d3c0ad723c0378e6dbf7467eb95e8ecd9ef648710669556f00936343e26429',
        'common/inventory_profile.cpp': 'cfe86e397924f66c2c9046d2afee9c545b4ee731b7f87990c406e8a4cc11304e',
    },
    'traditional': {
        SOURCE: '8b814c340047e17eabe9764c2e1dccdbd000b8c07c69140065f6c911bdef87b1',
        'zone/client_packet.cpp': '6ec0b41068548cd05d0e4eb59d661cb3b5b200425fb06eaf103898846892b106',
        'zone/inventory.cpp': 'be4b9d053fcfc012a4f3a71447aa36da39d03f9913d2323e1931f442632f5cbb',
        'common/inventory_profile.cpp': 'f26243ed757c7c3e75d30e0405774ddcb39cb9db0ae47b7ad70ece1031c42e31',
    }
}
FERRY_PACKET = '222ea00becc0361745fe92dd4a2235969acb123ee2bd5608dbf96c4824b128dd'
# ae16ef0 changes only augment validation. The MoveItem handler and
# all other guarded sources are identical. Accept only pristine/ferry bytes.
QUALIFIED_PACKETS = (FERRY_PACKET,
    '52b7c1ed9a2b09bbfddd402a31aee1395971ef7bf83b900b9a9300cd27a3dac2',
    '81eb3d97bde4aed1021e8e4fbfc412ad10f37bd240dce79b199ca7616219581a')
ENTRY = b'\nbool Client::Process() {\n'
CONNECTED = b'\n\tif (Connected() || IsLD()) {\n'
CALL = (b'\t\tif (Connected() && !IsLD()) {\n'
        b'\t\t\tTrascInventoryMove::Poll(*this, [this](EQApplicationPacket* p) { Handle_OP_MoveItem(p); });\n'
        b'\t\t}\n')


def _include(profile):
    flag = b'#define TRASC_CUSTOM_INVENTORY 1\n' if profile == 'custom' else b''
    return b'\n' + flag + b'#include "trasc_inventory_move.h"\n'


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def metadata(profile):
    return dict(format=1, profile=profile, header_sha256=_sha(BUNDLED.read_bytes()),
                hook_sha256=_sha(_include(profile) + CALL), source_sha256=GUARDS[profile][SOURCE])


def _read(path):
    if path.is_symlink() or path.parent.is_symlink():
        raise ValueError('Inventory support cannot follow source links')
    if not path.exists():
        return None
    if not path.is_file() or path.stat().st_size > 4 * 1024 * 1024:
        raise ValueError('Invalid inventory adapter source file')
    return path.read_bytes()


def output_files(root, profile):
    """Verify a clean or already patched tree. A different unmodified fork may still compile."""
    root = Path(root)
    header = _read(root / HEADER)
    original = _read(root / SOURCE) or b''
    code = original.replace(b'\r\n', b'\n')
    include = _include(profile)
    managed = header is not None or b'trasc_inventory_move.h' in code or b'TrascInventoryMove::' in code
    if managed:
        # Reverse just our hook, then authenticate the entire original file.
        code = code.replace(include + ENTRY, ENTRY, 1).replace(CONNECTED + CALL, CONNECTED, 1)
    for name, expected in GUARDS[profile].items():
        data = code if name == SOURCE else (_read(root / name) or b'').replace(b'\r\n', b'\n')
        digest = _sha(data)
        if digest == expected or (profile == 'custom' and name == 'zone/client_packet.cpp' and digest in QUALIFIED_PACKETS):
            continue
        if managed or profile == 'traditional':
            raise ValueError('Inventory move source changed: ' + name)
        return {}
    if code.count(ENTRY) != 1 or code.count(CONNECTED) != 1:
        raise ValueError('Cannot identify the inventory move hook')
    code = code.replace(ENTRY, include + ENTRY).replace(CONNECTED, CONNECTED + CALL)
    if b'\r\n' in original:
        code = code.replace(b'\n', b'\r\n')
    expected_header = BUNDLED.read_bytes()
    if managed and (header != expected_header or original != code):
        raise ValueError('Incomplete or edited inventory move hook. Restore the original server source before rebuilding.')
    return {HEADER: expected_header, SOURCE: code}


def _replace(path, data):
    temp = path.with_name(path.name + '.new-' + secrets.token_hex(8))
    try:
        with temp.open('xb') as target:
            target.write(data)
            target.flush()
            os.fsync(target.fileno())
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def prepare(root, profile):
    root = Path(root)
    files = output_files(root, profile)
    if not files:
        return None
    if not (root / HEADER).exists():
        _replace(root / HEADER, files[HEADER])
        try:
            _replace(root / SOURCE, files[SOURCE])
        except BaseException:
            (root / HEADER).unlink(missing_ok=True)
            raise
    return metadata(profile)


def deployed(engine):
    """Check once when starting the zone launcher. Old deployments remain playable."""
    if engine.profile not in GUARDS:
        return False
    root = engine.work / 'server/bin'
    info, zone = root / 'build-info.json', root / 'zone'
    try:
        if root.parent.is_symlink() or root.is_symlink() or zone.is_symlink() or not zone.is_file():
            return False
        receipt = json.loads(_read(info) or b'{}')
        if not isinstance(receipt, dict) or receipt.get('inventory_bridge') != metadata(engine.profile):
            return False
        with zone.open('rb') as stream:
            return hashlib.file_digest(stream, 'sha256').hexdigest() == receipt.get('zone_sha256')
    except (OSError, ValueError, TypeError):
        return False


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('server')
    parser.add_argument('profile', choices=tuple(GUARDS))
    args = parser.parse_args()
    result = prepare(args.server, args.profile)
    if not result:
        raise SystemExit('This source does not match the qualified movement code')
    print(json.dumps(result, sort_keys=True))
