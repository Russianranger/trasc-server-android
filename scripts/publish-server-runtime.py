#!/usr/bin/env python3
"""Publish an ARM64 server runtime under a new digest-derived release tag."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

REPOSITORY = 'Russianranger/trasc-server-android'
LOCK = Path(__file__).resolve().parents[1] / 'app/src/main/assets/server-runtime-lock.json'
ARCHIVE = 'runtime-arm64.tar.gz'
MANIFEST = 'runtime-manifest.json'
LEGACY = {'custom': 'runtime-v1', 'traditional': 'traditional-runtime-v1'}


def require(value, message):
    if not value:
        raise ValueError(message)


def gh(*args):
    return subprocess.check_output(['gh', *map(str, args)], text=True).strip()


def api(path, *options):
    return json.loads(gh('api', *options, f'repos/{REPOSITORY}/{path}'))


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def tag_for(family, sha):
    require(family in LEGACY and re.fullmatch('[0-9a-f]{64}', sha), 'Invalid runtime digest or family')
    return f'runtime-{family}-{sha[:16]}'


def url_for(tag):
    return f'https://github.com/{REPOSITORY}/releases/download/{tag}/{ARCHIVE}'


def validate(folder, family, lock=None):
    manifest = json.loads((folder / MANIFEST).read_bytes())
    archive = folder / ARCHIVE
    require(manifest['file'] == ARCHIVE and manifest['format'] == 1 and manifest['architecture'] == 'arm64',
            'Invalid archive format')
    require(manifest.get('profile', 'custom') == family, 'Unexpected runtime profile')
    require(family != 'traditional' or manifest.get('build_adapter') == 1, 'Unexpected Traditional build adapter')
    require(manifest['bytes'] == archive.stat().st_size and manifest['sha256'] == digest(archive),
            'Runtime differs from its manifest')
    require(isinstance(manifest['runtime'], str) and re.fullmatch('[0-9a-zA-Z._-]+', manifest['runtime'])
            and re.fullmatch('[0-9a-f]{40}', manifest['source_commit']), 'Invalid runtime or commit')
    tag = tag_for(family, manifest['sha256'])
    if lock is not None:
        require(all(lock[key] == manifest[key] for key in ('sha256', 'file', 'source_commit', 'bytes'))
                and manifest['runtime'] == lock['version'] and url_for(tag) == lock['url'],
                'Archive differs from the release lock in the APK')
    return manifest, tag


def find_release(tag):
    pages = api('releases?per_page=100', '--paginate', '--slurp')
    return next((release for page in pages for release in page if release['tag_name'] == tag), None)


def verify_assets(release, expected, complete):
    present = set()
    for asset in release['assets']:
        name = asset['name']
        require(name in expected and name not in present, 'Unexpected or duplicate runtime release asset')
        require((asset['size'], asset['digest']) == expected[name], f'Existing asset differs: {name}')
        present.add(name)
    require(not complete or present == set(expected), 'Incomplete public runtime release')
    return present


def verify_public(tag, commit, expected):
    release = api('releases/tags/' + tag)
    verify_assets(release, expected, True)
    require(not release['draft'] and release['prerelease'], 'Unexpected runtime release status')
    require(api('git/ref/tags/' + tag)['object']['sha'] == commit, 'Unexpected runtime tag target')
    with tempfile.TemporaryDirectory() as directory:
        copy = Path(directory) / ARCHIVE
        subprocess.run(['curl', '-fsSL', '--retry', '4', '--retry-all-errors', url_for(tag), '-o', copy], check=True)
        require((copy.stat().st_size, 'sha256:' + digest(copy)) == expected[ARCHIVE], 'Public runtime checksum differs')
    print('Verified public ARM64 runtime', url_for(tag), expected[ARCHIVE][1], flush=True)


def publish(folder, family, manifest, tag, release, evidence=()):
    commit = manifest['source_commit']
    files = [folder / ARCHIVE, folder / MANIFEST, *(folder / name for name in evidence)]
    expected = {item.name: (item.stat().st_size, 'sha256:' + digest(item)) for item in files}
    if release is None:
        gh('release', 'create', tag, '--repo', REPOSITORY, '--target', commit, '--draft', '--prerelease',
           '--latest=false', '--title', f"ARM64 server runtime · {family} {manifest['runtime']} · {manifest['sha256'][:12]}",
           '--notes', f"Offline ARM64 {family} server toolchain. Import {ARCHIVE} in the launcher. "
                       f"SHA-256: `{manifest['sha256']}`. The archive and its checksum are fixed for this tag.")
        release = find_release(tag)
        require(release is not None, 'Created draft runtime release was not found')
    present = verify_assets(release, expected, not release['draft'])
    if release['draft']:
        require(release['target_commitish'] == commit, 'Draft belongs to a different runtime build')
        for item in files:
            if item.name not in present:
                gh('release', 'upload', tag, item, '--repo', REPOSITORY)
        verify_assets(api('releases/' + str(release['id'])), expected, True)
        gh('release', 'edit', tag, '--repo', REPOSITORY, '--draft=false', '--prerelease', '--latest=false')
    verify_public(tag, commit, expected)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('family', choices=LEGACY)
    parser.add_argument('--qualified-directory', type=Path,
                        help='Publish a newly built and qualified runtime. The default freezes the legacy release.')
    parser.add_argument('--evidence', action='append', choices=('traditional-build-verification.json',
                                                               'server-build-verification.json'), default=[])
    args = parser.parse_args()
    require(os.environ.get('GITHUB_REPOSITORY') == REPOSITORY, 'Expected the TRASC repository')
    family = args.family
    if args.qualified_directory:
        manifest, tag = validate(args.qualified_directory, family)
        require(manifest['source_commit'] == os.environ['GITHUB_SHA'] and os.environ['GITHUB_REF'] == 'refs/heads/main',
                'Future toolchain publication requires a qualified main build')
        publish(args.qualified_directory, family, manifest, tag, find_release(tag), args.evidence)
        return
    lock = json.loads(LOCK.read_text())['archives'][family]
    tag = tag_for(family, lock['sha256'])
    release = find_release(tag)
    # Once frozen, the original mutable tag is no longer required for verification.
    source = tag if release and not release['draft'] else LEGACY[family]
    with tempfile.TemporaryDirectory() as name:
        folder = Path(name)
        gh('release', 'download', source, '--repo', REPOSITORY, '--pattern', MANIFEST,
           '--pattern', ARCHIVE, '--dir', folder)
        manifest, verified_tag = validate(folder, family, lock)
        require(tag == verified_tag, 'Unexpected content-addressed release tag')
        publish(folder, family, manifest, tag, release)


if __name__ == '__main__':
    main()
