"""Repair the exact December 1 upstream dump for TRASC Beta 0.7.1.

The known archive has two malformed introductory comments. Only that preamble
and the four explicitly retained default gameplay values are changed. All SQL
statements and remaining data stay byte-identical. This is not a general SQL
rewriter and refuses any other archive.
"""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile

SOURCE_SHA256 = '3908a260b68d2507d4a470bf1a29bf8ee7a3840943c3b66c5482280018a7e836'
HEADER_SHA256 = 'd3b47100b2a573de928275e60bcf3970b803d738ca5c7db0dd1ecd785907308e'
PREFERENCES = {
    'Custom:AbsolutePetLimit': ('15', '9'),
    'Custom:StarvationDeath': ('true', 'false'),
    'Custom:NPCWeaponModelProcs': ('true', 'false'),
    'Custom:BazaarExileUnauthedClients': ('true', 'false'),
}


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def repair(source, output):
    source, output = Path(source), Path(output)
    if source.resolve() == output.resolve():
        raise ValueError('Keep the original archive; choose a separate output')
    if sha(source) != SOURCE_SHA256:
        raise ValueError('This is not the verified December 1 release-peq.zip')
    counts = dict.fromkeys(PREFERENCES, 0)
    original_sql, repaired_sql = hashlib.sha256(), hashlib.sha256()
    original_body, restored_body = hashlib.sha256(), hashlib.sha256()
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_name(output.name + '.part')
    try:
        with zipfile.ZipFile(source) as archive:
            if archive.namelist() != ['release-peq.sql']:
                raise ValueError('Unexpected seed archive layout')
            with archive.open('release-peq.sql') as inp, zipfile.ZipFile(temporary, 'w') as result:
                header = b''.join(inp.readline() for _ in range(24))
                if hashlib.sha256(header).hexdigest() != HEADER_SHA256:
                    raise ValueError('The broken introductory comments have changed')
                original_sql.update(header)
                lines = header.splitlines(keepends=True)
                fixed_header = b''.join(lines[:7]) + (
                    b'-- Import: mysql -u root < release-peq.sql (creates database `release_peq`)\n'
                    b'-- TRASC repair: malformed duplicated preamble removed; default gameplay preferences retained.\n')
                info = zipfile.ZipInfo('release-peq.sql', (2026, 12, 4, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = 0o100644 << 16
                with result.open(info, 'w', force_zip64=True) as out:
                    out.write(fixed_header)
                    repaired_sql.update(fixed_header)
                    for line in inp:
                        original_sql.update(line)
                        original_body.update(line)
                        fixed = line
                        for rule, (before, after) in PREFERENCES.items():
                            old = f"(1,'{rule}','{before}',".encode()
                            if line.startswith(old):
                                new = f"(1,'{rule}','{after}',".encode()
                                fixed = new + line[len(old):]
                                counts[rule] += 1
                                # Independently reverse the authorized value change
                                # for the complete remaining-SQL identity receipt.
                                restored_body.update(old + fixed[len(new):])
                                break
                        else:
                            restored_body.update(fixed)
                        out.write(fixed)
                        repaired_sql.update(fixed)
        if set(counts.values()) != {1}:
            raise ValueError('Each preferred default rule must occur exactly once')
        if original_body.digest() != restored_body.digest():
            raise ValueError('Unexpected changes outside the authorized repairs')
        temporary.replace(output)
    finally:
        temporary.unlink(missing_ok=True)
    report = {
        'source_sha256': SOURCE_SHA256,
        'output_sha256': sha(output),
        'source_sql_sha256': original_sql.hexdigest(),
        'output_sql_sha256': repaired_sql.hexdigest(),
        'unchanged_sql_body_after_reversing_four_rules_sha256': original_body.hexdigest(),
        'removed_malformed_preambles': 2,
        'preferred_default_rules': {rule: values[1] for rule, values in PREFERENCES.items()},
        'rule_change_counts': counts,
        'changes': 'Introductory comments and four default rule values only; no schema or content rows removed.',
    }
    output.with_suffix('.json').write_text(json.dumps(report, indent=2) + '\n')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', required=True)
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    print(json.dumps(repair(args.source, args.output), indent=2))
