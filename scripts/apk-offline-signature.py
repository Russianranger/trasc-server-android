#!/usr/bin/env python3
"""Transport a standard apksigner signature for one exact qualified APK.

The recipe contains public signatures/certificate bytes only. It cannot sign a
different build. Publication still requires Android's apksigner verification.
"""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import struct

def sha(data):
    return hashlib.sha256(data).hexdigest()

def layout(data):
    start = max(0, len(data) - 65557)
    end = data.rfind(b'PK\x05\x06', start)
    if end < 0 or len(data) < end + 22:
        raise ValueError('APK has no ZIP end record')
    signature, disk, cd_disk, disk_count, count, size, offset, comment = struct.unpack_from('<4s4H2IH', data, end)
    if disk or cd_disk or disk_count != count or count == 65535 or offset + size != end or end + 22 + comment != len(data):
        raise ValueError('Unsupported APK ZIP layout')
    return offset, end

def create(unsigned, signed, commit, run, identity):
    offset, end = layout(unsigned)
    signed_offset, signed_end = layout(signed)
    block = signed[offset:signed_offset]
    if (unsigned[:offset] != signed[:offset] or unsigned[offset:end] != signed[signed_offset:signed_end]
            or not 32 <= len(block) <= 1024*1024 or block[-16:] != b'APK Sig Block 42'):
        raise ValueError('Signing changed payload bytes; cannot create a public signature recipe')
    recipe = {'format': 1, 'build_commit': commit, 'build_run': int(run),
              'application_id': identity['application_id'], 'certificate_sha256': identity['certificate_sha256'],
              'unsigned_sha256': sha(unsigned), 'signed_sha256': sha(signed),
              'insert_offset': offset, 'block_base64': base64.b64encode(block).decode(),
              'eocd_base64': base64.b64encode(signed[signed_end:]).decode()}
    if apply(unsigned, recipe) != signed:
        raise ValueError('Signature reconstruction differs from the signed APK')
    return recipe

def apply(unsigned, recipe):
    if recipe['format'] != 1 or sha(unsigned) != recipe['unsigned_sha256']:
        raise ValueError('This signature belongs to a different unsigned APK')
    offset, end = layout(unsigned)
    block = base64.b64decode(recipe['block_base64'], validate=True)
    eocd = base64.b64decode(recipe['eocd_base64'], validate=True)
    if (offset != recipe['insert_offset'] or not 32 <= len(block) <= 1024*1024
            or block[-16:] != b'APK Sig Block 42' or len(eocd) > 65557):
        raise ValueError('Invalid public signature recipe')
    signed = unsigned[:offset] + block + unsigned[offset:end] + eocd
    layout(signed)
    if sha(signed) != recipe['signed_sha256']:
        raise ValueError('Reconstructed APK differs from the signed artifact')
    return signed

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation', choices=('create', 'apply'))
    parser.add_argument('--unsigned', type=Path, required=True)
    parser.add_argument('--signed', type=Path, required=True)
    parser.add_argument('--recipe', type=Path, required=True)
    parser.add_argument('--build-commit')
    parser.add_argument('--build-run', type=int)
    args = parser.parse_args()
    if args.operation == 'create':
        if not args.build_commit or not args.build_run:
            parser.error('create requires the qualified build commit and run')
        identity = json.loads(Path('docs/release-signing.json').read_text())
        record = create(args.unsigned.read_bytes(), args.signed.read_bytes(), args.build_commit, args.build_run, identity)
        args.recipe.write_text(json.dumps(record, indent=2) + '\n')
    else:
        record = json.loads(args.recipe.read_text())
        args.signed.write_bytes(apply(args.unsigned.read_bytes(), record))
    print(json.dumps({k: record[k] for k in ('build_commit','build_run','signed_sha256','certificate_sha256')}))
