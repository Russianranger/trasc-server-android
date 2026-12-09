"""Identify alternate game clients and keep their imports separate from stock client repairs."""
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import struct
import time
import uuid

from custom_deployment import confined
from managed_content import client_file

LABELS = {'rof2': 'Rain of Fear II', 'takp': 'TAKP', 'hailstone': 'Project Hailstone', 'tob': 'The Outer Brood'}
PROTOCOLS = {'rof2': 'RoF2', 'takp': 'TAKP', 'hailstone': 'RoF2', 'tob': 'ToB'}
TOB_BUILD = 'Sep 11 2025 11:54:10'
# Published client #630 identifier in straps-eq/eqemupatcher-ascendant, f0e0895, MainForm.cs.
# MD5 is used only to match the catalog. Retain SHA-256 independently for change detection.
TOB_CATALOG_MD5 = '23dd81d7fab1808db93a9f6ec9bea89c'
# SHA-256 of the actual executables from projecthailstone's v0.7.5-beta release ZIPs.
HAIL_BUILDS = {
    '0bb269b9f19938a5ff4bf1f8243777f04c4c6e53d8b23cd46efe35023af88523': '0.7.5-beta',
    '3ef7778f392e61f76bd00e7ee5607d28a9a2a82820577967f91cc5daa4c30db6': '0.7.5-beta',
}
# projecthailstone/hailstone-client, src/core/asset_folder.cpp, asset_folder_required_files
# and asset_folder_rof2_files. EQ's executable is optional for this replacement client.
HAIL_ASSETS = (
    'spells_us.txt', 'eqstr_us.txt', 'dbstr_us.txt', 'eqlsstr_us.txt', 'resources/skillcaps.txt',
    'resources/basedata.txt', 'racedata.txt', 'resources/globalload.txt', 'global_chr.s3d',
    'sky.s3d', 'uifiles/default/equi_animations.xml', 'soundassets.txt',
    'resources/ondemandresources.txt', 'resources/spellrequirementassociations.txt',
    'resources/playercustomization.txt', 'spellsnew.edd')
MAX_PROGRAM = 512 * 1024**2


def kind(engine):
    return getattr(engine, 'client_kind', 'takp' if engine.profile == 'takp' else 'rof2')


def alternate(engine):
    return kind(engine) in ('hailstone', 'tob')


def guard_operation(engine, op):
    if not alternate(engine):
        return
    if kind(engine) == 'tob' and op == 'prepare_client':
        raise ValueError('The Outer Brood currently supports import and inspection only. Select Check client compatibility.')
    if op.startswith(('client_dll_', 'client_4gb_', 'client_addons_', 'client_spellbook_',
                      'client_connection_', 'matched_release_', 'client_settings')) or op in (
            'setup_matched_install', 'apply_spell_test', 'restore_spell_test', 'import_client_ui',
            'activate_client_ui', 'restore_client_ui', 'export_client', 'set_takp_skeletons'):
        raise ValueError(f'{LABELS[kind(engine)]} uses its own client files. Open Client compatibility in this profile.')


def _machine(header, size):
    if len(header) >= 64 and header[:4] == b'\x7fELF' and header[4:7] == b'\x02\x01\x01':
        elf_type, machine = struct.unpack_from('<HH', header, 16)
        phoff = struct.unpack_from('<Q', header, 32)[0]
        phsize, phnum = struct.unpack_from('<HH', header, 54)
        if elf_type in (2, 3) and phoff >= 64 and phsize >= 56 and phnum and phoff + phsize*phnum <= size:
            return 'elf', {183:'aarch64', 62:'x86_64'}.get(machine, 'unknown')
    if len(header) >= 64 and header[:2] == b'MZ':
        pe = int.from_bytes(header[60:64], 'little')
        if pe >= 64 and pe + 26 <= len(header) and header[pe:pe+4] == b'PE\0\0':
            machine, sections = struct.unpack_from('<HH', header, pe + 4)
            optional, flags, magic = struct.unpack_from('<HHH', header, pe + 20)
            end = pe + 24 + optional + 40 * sections
            if 0 < sections <= 96 and end <= min(len(header), size) and optional >= 96 and flags & 2 and not flags & 0x2000:
                for offset in range(pe + 24 + optional, end, 40):
                    length, start = struct.unpack_from('<II', header, offset + 16)
                    if length and (start < end or start + length > size):
                        return '', 'unknown'
                return 'pe', {(0x8664, 0x20b): 'x86_64', (0x14c, 0x10b): 'x86'}.get((machine, magic), 'unknown')
    return '', 'unknown'


def is_64bit_windows(header, size):
    return _machine(header, size) == ('pe', 'x86_64')


def binary_info(stream, size, selected, cancel):
    if size > MAX_PROGRAM:
        raise ValueError('Client executable exceeds the supported inspection size.')
    digest = hashlib.sha256()
    catalog = hashlib.md5(usedforsecurity=False) if selected == 'tob' else None
    needed = ({b'Hailstone', b'--game-dir'} if selected == 'hailstone'
              else {b'Sep 11 2025', b'11:54:10'} if selected == 'tob' else set())
    carry = b''
    header = stream.read(1024**2)
    fmt, arch = _machine(header, size)
    block = header
    while block:
        cancel()
        digest.update(block)
        if catalog is not None:
            catalog.update(block)
        if needed:
            chunk = carry + block
            needed = {marker for marker in needed if marker not in chunk}
            carry = chunk[-32:]
        block = stream.read(1024**2)
    if selected == 'hailstone' and (needed or (fmt, arch) not in (
            ('pe','x86_64'), ('elf','aarch64'), ('elf','x86_64'))):
        raise ValueError('Expected the Project Hailstone Windows x64 or Linux x64/ARM64 program and UI package.')
    known_tob = catalog is not None and catalog.hexdigest() == TOB_CATALOG_MD5
    if selected == 'tob' and ((needed and not known_tob) or (fmt, arch) != ('pe', 'x86_64')):
        raise ValueError(f'Unrecognized ToB executable. The known Windows x64 build has markers for {TOB_BUILD}.')
    fingerprint = digest.hexdigest()
    result = {'format': fmt, 'architecture': arch, 'fingerprint': fingerprint}
    if selected == 'tob':
        result.update(catalog_match=known_tob, build=TOB_BUILD)
    elif selected == 'hailstone':
        result.update(catalog_match=fingerprint in HAIL_BUILDS, build=HAIL_BUILDS.get(fingerprint, ''))
    return result


def archive_layout(members, selected):
    """Same case-insensitive layout check for a ZIP preview and its extracted staging tree."""
    records = {}
    for path in members:
        name = path.as_posix().casefold()
        if name in records:
            raise ValueError('Ambiguous client ZIP member: ' + str(path))
        records[name] = path
    programs = ('hailstone.exe', 'hailstone') if selected == 'hailstone' else ('eqgame.exe',)
    exes = [path for path in records.values() if path.name.casefold() in programs]
    if len(exes) > 1:
        raise ValueError('Choose a ZIP containing a single client program for one platform.')
    exe = exes[0] if exes else None
    if selected == 'tob':
        if not exe or not any(p.parent == exe.parent and p.suffix.casefold() in ('.eqg','.s3d') for p in records.values()):
            raise ValueError('Choose a complete ToB Windows x64 client folder with eqgame.exe and its game assets.')
        return exe, exe.parent
    assets = [p.parent for p in records.values() if p.name.casefold() == 'eqlsstr_us.txt']
    if len(assets) > 1:
        raise ValueError('Choose one owned game asset directory at a time.')
    asset = assets[0] if assets else None
    if asset is not None:
        missing = [item for item in HAIL_ASSETS if (asset/item).as_posix().casefold() not in records]
        if not any(p.parent == asset and p.name.casefold().startswith('snd') and
                   p.suffix.casefold() == '.pfs' for p in records.values()):
            missing.append('snd*.pfs')
        if missing:
            raise ValueError('Hailstone game assets are incomplete. Missing ' + ', '.join(missing[:5]) + '.')
    if exe is not None:
        root = exe.parent
        if ((root / 'ui/modern/ui.ini').as_posix().casefold() not in records or
                not any(p.parent.as_posix().casefold() == (root/'shaders').as_posix().casefold()
                        and p.suffix.casefold() == '.spv' for p in records.values())):
            raise ValueError('Hailstone needs its packaged ui/modern/ui.ini and compiled shaders/*.spv beside the executable.')
        if asset is not None and not asset.is_relative_to(root):
            raise ValueError('Import the Hailstone program and game asset folders in separate ZIPs, or put the assets inside the program folder.')
    elif asset is None:
        raise ValueError('Choose the Hailstone program ZIP, or a complete owned RoF2 or Live game asset ZIP.')
    return exe, asset


def _rotate(engine, root, name):
    current = confined(engine, engine.work/'client'/name)
    previous = confined(engine, current.parent/('previous' if name == 'current' else name+'-previous'))
    if previous.exists():
        shutil.rmtree(previous)
    if current.exists():
        os.replace(current, previous)
    try:
        os.replace(root, current)
    except Exception:
        if previous.exists():
            os.replace(previous, current)
        raise


def install(engine, stage, stats):
    from engine import atomic_json
    selected = kind(engine)
    members = (PurePosixPath(p.relative_to(stage)) for p in stage.rglob('*') if p.is_file() and p.stat().st_size)
    exe, asset = archive_layout(members, selected)
    if exe is None:
        root = stage/asset
        atomic_json(root/'trasc-assets.json', {'id': uuid.uuid4().hex})
        engine.check_cancel()
        _rotate(engine, root, 'hailstone-assets')
        receipt = engine.work/'client/current/trasc-client.json'
        program = _receipt(engine, receipt)
        if program.get('client_kind') == 'hailstone' and (program.get('asset_dir') or program.get('prepared')):
            program.update(asset_dir='', prepared=False)
            atomic_json(receipt, program)
        return {'message':'Hailstone game assets imported. Import the Windows x64 program if needed, then choose Prepare client.',
                'client':summary(engine)}
    root = stage/exe.parent
    with (stage/exe).open('rb') as stream:
        identity = binary_info(stream, (stage/exe).stat().st_size, selected, engine.check_cancel)
    record = dict(identity, imported=True, imported_at=time.time(), client_kind=selected, files=stats['files'],
                  bytes=stats['bytes'], executable=exe.name, prepared=False,
                  asset_dir=asset.relative_to(exe.parent).as_posix() if asset is not None else '')
    atomic_json(root/'trasc-client.json', record)
    engine.check_cancel()
    _rotate(engine, root, 'current')
    return {'message':summary(engine)['message'], 'client':record}


def _receipt(engine, path):
    target = confined(engine, path)
    if not target.exists():
        return {}
    if not target.is_file() or target.stat().st_size > 65536:
        raise ValueError('Invalid client import receipt. Import this client again.')
    result = json.loads(target.read_text())
    if not isinstance(result, dict):
        raise ValueError('Invalid client import receipt. Import this client again.')
    return result


def _asset_location(engine, record):
    relative = record.get('asset_dir', '')
    if relative:
        part = PurePosixPath(relative)
        if part.is_absolute() or '..' in part.parts or '\\' in relative:
            raise ValueError('Invalid game asset directory in the import receipt.')
        path = confined(engine, engine.work/'client/current'/part)
        return (path, 'bundled') if path.is_dir() else (None, '')
    path = engine.work/'client/hailstone-assets'
    generation = _receipt(engine, path/'trasc-assets.json').get('id')
    return (path, generation) if isinstance(generation, str) and generation else (None, '')


def _status(engine, full):
    selected = kind(engine)
    label = LABELS[selected]
    result = dict(kind=selected, label=label, protocol=PROTOCOLS[selected], architecture='', fingerprint='',
                  verification='missing', launch_supported=False, prepared=False, assets_present=False, program_present=False)
    root = engine.work/'client/current'
    record = _receipt(engine, root/'trasc-client.json')
    if selected == 'hailstone':
        assets, generation = _asset_location(engine, record)
        result['assets_present'] = assets is not None
    if not record.get('imported'):
        result['message'] = (f'Import the {label} Windows x64 program ZIP.' if selected == 'hailstone'
                             else f'Import an owned {label} game ZIP in this profile.')
        return result
    present = record.get('executable', 'eqgame.exe')
    valid_names = ('hailstone.exe','hailstone') if selected == 'hailstone' else ('eqgame.exe',)
    if not isinstance(present, str) or present.casefold() not in valid_names:
        raise ValueError(f'Unexpected executable in the {label} import receipt. Import the correct client again.')
    exe = confined(engine, root/present)
    if not exe.is_file():
        raise ValueError(f'{present} is missing. Import the {label} program again.')
    result['program_present'] = True
    if full:
        with exe.open('rb') as stream:
            info = binary_info(stream, exe.stat().st_size, selected, engine.check_cancel)
        if alternate(engine) and record.get('fingerprint') != info['fingerprint']:
            raise ValueError('Executable changed since import. Review the source and import the intended build again.')
        result.update(info)
    else:
        result.update({key:record.get(key,'') for key in ('format','architecture','fingerprint','build','catalog_match')})
    if not alternate(engine):
        result.update(verification='imported', launch_supported=True, message=f'{label} uses the standard client workflow for this profile.')
        if full and (result['format'], result['architecture']) != ('pe','x86'):
            raise ValueError(f'{label} requires the Windows 32-bit x86 executable.')
        return result
    if record.get('client_kind') != selected:
        raise ValueError(f'The imported program belongs to another client type. Import {label} here.')
    result['verification'] = 'recognized'
    if selected == 'tob':
        result['verification'] = 'recognized' if result.get('catalog_match') else 'candidate'
        evidence = ('Executable matches the published ToB release #630 fingerprint.'
                    if result.get('catalog_match') else f'Windows x64 executable has the {TOB_BUILD} ToB markers; its fingerprint differs from release #630.')
        locations = ('server/login_opcodes_tob.conf', 'server/assets/opcodes/login_opcodes_tob.conf',
                     'sources/current/loginserver/login_util/login_opcodes_tob.conf')
        result['server_evidence'] = next((p for p in locations if (engine.work/p).is_file()), '')
        pairing = ('ToB login opcodes found at ' + result['server_evidence'] + '. Confirm the world implements the ToB game protocol.'
                   if result['server_evidence'] else 'Joining a world requires a ToB login listener and game protocol.')
        result['message'] = evidence + ' Inspection only. ' + pairing + ' This launcher has no verified ToB launch adapter.'
        return result
    if result.get('build'):
        result['label'] += ' ' + result['build']
    if result['format'] != 'pe':
        result['message'] = 'Hailstone Linux program recognized. The Android launcher runs the Windows x64 package through Wine. Import that package here to try launching.'
        return result
    if not assets:
        result['message'] = 'Windows x64 Hailstone program recognized. Use Import client ZIP again for the complete owned EQ game asset folder.'
        return result
    port = engine.config.get('login_port', 5999)
    result['prepared'] = (record.get('prepared') is True and record.get('prepared_assets') == generation
                          and record.get('login_port') == port)
    if result['prepared']:
        name = record.get('host_file', 'eqhost.txt')
        if not isinstance(name, str) or name.casefold() != 'eqhost.txt':
            raise ValueError('Prepare Hailstone again to restore its local endpoint.')
        host = confined(engine, assets/name)
        result['prepared'] = host.is_file() and host.stat().st_size < 4096 and host.read_bytes() == _local_host(port)
    result['launch_supported'] = result['prepared']
    result['message'] = ('Experimental Windows x64 launch is available. Confirm Vulkan 1.3 support and log in to your RoF2-compatible server on device.'
                         if result['prepared'] else 'Hailstone program and game assets found. Choose Prepare client to set the local login endpoint.')
    return result


def _report(engine, full):
    try:
        return _status(engine, full)
    except (ValueError, OSError, TypeError, UnicodeError) as error:
        selected = kind(engine)
        return dict(kind=selected, label=LABELS[selected], protocol=PROTOCOLS[selected],
                    architecture='', fingerprint='', verification='attention', launch_supported=False,
                    prepared=False, assets_present=False, program_present=False, message=str(error))


def summary(engine):
    """Use the import receipt for routine state polling; never reread the executable here."""
    return _report(engine, False)


def inspect(engine):
    return _report(engine, True)


def _local_host(port):
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError('Invalid configured local login port.')
    return f'[LoginServer]\r\nHost=127.0.0.1:{port}\r\n'.encode('ascii')


def prepare(engine):
    from engine import atomic_json
    status = inspect(engine)
    if kind(engine) != 'hailstone' or status.get('format') != 'pe' or not status['assets_present']:
        raise ValueError(status['message'])
    root = engine.work/'client/current'
    record = _receipt(engine, root/'trasc-client.json')
    assets, generation = _asset_location(engine, record)
    port = engine.config.get('login_port', 5999)
    host = client_file(assets, 'eqhost.txt')
    data = _local_host(port)
    if not host.is_file() or host.stat().st_size != len(data) or host.read_bytes() != data:
        engine._apply_client_changes(assets, {host: data})
    record.update(prepared=True, prepared_assets=generation, login_port=port, host_file=host.name)
    atomic_json(root/'trasc-client.json', record)
    return {'client':record, 'message': f'Hailstone game assets prepared for 127.0.0.1:{port}. In Hailstone, select this endpoint if you previously saved a different server.'}
