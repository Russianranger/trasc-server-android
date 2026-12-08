"""Release one tested, offline-signed launcher build. No signing secrets in CI."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time


def call(*args):
    return subprocess.check_output(args, text=True).strip()


def api(path):
    return json.loads(call('gh', 'api', 'repos/' + repository + '/' + path))


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def require(condition, reason):
    if not condition:
        raise SystemExit(reason)


def inspect(apk, version, code):
    signature = call(tools / 'apksigner', 'verify', '--verbose', '--print-certs', apk)
    certs = [line.split(': ', 1)[1] for line in signature.splitlines()
             if 'certificate SHA-256 digest:' in line and line.startswith('Signer #')]
    require(certs == [identity['certificate_sha256']], 'Signing identity changed')
    badging = call(tools / 'aapt', 'dump', 'badging', apk)
    expected = f"package: name='{identity['application_id']}' versionCode='{code}' versionName='{version}'"
    require(badging.startswith(expected) and "native-code: 'arm64-v8a'" in badging,
            'Unexpected package, version or architecture')
    print(badging.splitlines()[0], certs[0], flush=True)
    return signature


repository = 'Russianranger/trasc-server-android'
tag = 'v0.9.2-beta'
source = os.environ['GITHUB_SHA']
require(os.environ['GITHUB_REPOSITORY'] == repository
        and os.environ['GITHUB_REF'] == 'refs/heads/main'
        and os.environ['GITHUB_EVENT_NAME'] == 'push', 'Expected a main push')
tools = Path(os.environ['ANDROID_HOME']) / 'build-tools/35.0.0'
identity = json.loads(Path('docs/release-signing.json').read_text())
proof = Path('docs/offline-signature-092.json')
recipe = json.loads(proof.read_text())
build = recipe['build_commit']
run_id = int(recipe['build_run'])
run = api(f'actions/runs/{run_id}')
require(run['head_sha'] == build and run['conclusion'] == 'success'
        and run['path'] == '.github/workflows/launcher-beta.yml'
        and run['head_repository']['full_name'] == repository
        and run['event'] == 'push' and run['head_branch'] == 'feature/companion-move-092',
        'The APK must come from the reviewed launcher branch and passing workflow')
jobs = api(f'actions/runs/{run_id}/jobs')['jobs']
require({job['name'] for job in jobs if job['conclusion'] == 'success'}
        == {'apk', 'regression', 'android-focus', 'zone-custom', 'zone-traditional', *(f'browser ({i})' for i in range(4))}, 'Incomplete test run')
call('git', 'merge-base', '--is-ancestor', build, source)
changes = set(call('git', 'diff', '--name-only', build, source).splitlines())
require(changes <= {str(proof), 'scripts/publish-launcher-beta.py', '.github/workflows/publish-launcher-beta.yml',
                    'docs/release-092-beta-notes.md'}, 'Sources changed after qualification')
require(api('git/ref/heads/main')['object']['sha'] == source, 'Main advanced')
dist = Path('dist')
call('gh', 'run', 'download', str(run_id), '--name', 'launcher-beta-unsigned', '--dir', dist)
require((dist / 'launcher-commit.txt').read_text().strip() == build, 'Wrong build receipt')
apk = dist / 'trasc-server-android-beta-0.9.2.apk'
unsigned = dist / 'trasc-server-android-beta-0.9.2-unsigned.apk'
print(call(sys.executable, 'scripts/apk-offline-signature.py', 'apply', '--unsigned', unsigned,
           '--signed', apk, '--recipe', proof))
signature = inspect(apk, '0.9.2-beta', 101)
require(sha(apk) == recipe['signed_sha256'], 'Signed bytes changed')
receipt = dist / 'native-reuse.json'
for candidate in [apk, dist / 'previous.apk']:
    if candidate != apk:
        previous = api('releases/tags/v0.9.1-beta')
        matches = [asset for asset in previous['assets'] if asset['name'].lower().endswith('.apk')]
        require(len(matches) == 1, 'Expected one previously published beta APK')
        call('curl', '-fsSL', '--retry', '3', matches[0]['browser_download_url'], '-o', candidate)
        inspect(candidate, '0.9.1-beta', 100)
    print(call(sys.executable, 'scripts/reuse-launcher-native.py', 'verify',
               '--apk', candidate, '--receipt', receipt))

(dist / 'apk-signing.txt').write_text(signature + '\n')
(dist / 'SHA256SUMS').write_text(sha(apk) + '  ' + apk.name + '\n')
(dist / 'release-build.json').write_text(json.dumps(dict(
    file=apk.name, version='0.9.2-beta', version_code=101, application_id=identity['application_id'],
    commit=build, publication_commit=source, run_id=run_id, sha256=sha(apk),
    signing_certificate_sha256=identity['certificate_sha256']), indent=2) + '\n')
assets = [apk, dist / 'SHA256SUMS', dist / 'release-build.json', dist / 'apk-signing.txt', receipt]
# Only publish the inspected emulator renders from the qualified test run.
preview = dist / 'preview'
call('gh', 'run', 'download', str(run_id), '--name', 'companion-preview', '--dir', preview)
images = {
    "bags.png": "d1fbca51028c8ba05ffcd5fb188429e585450b8c2dd8244a7a072ccb8edd49a6",
    "classic.png": "0032e45d50336a9d2c0c80363463e8c403b5a155e43723388fbd045b71987adc",
    "dark.png": "680722fe6c5156b781a1f71df53b5554a636479777e4c09453c647d840385608",
    "keys.png": "128567f434885d965f48a532680b04269dffff969534607591735c1540f35885",
    "map.png": "4a851845097637ec44e61ace0a29426b8efdb0c345a15219f65f2c50ad2bae31",
    "move.png": "d6249abf669136d48964a9f8f8347fd6aafa602317b5098af84cb028a6085cd4",
    "spells.png": "8e9f164188017b65f5513bec3ca8cf4b7228a28bad55fe6c3e998b4e1038de23"
}
for image, digest in images.items():
    require(sha(preview / image) == digest, 'Unrecognized companion preview')
    assets.append(preview / image)
expected = {p.name: (p.stat().st_size, 'sha256:' + sha(p)) for p in assets}
notes = 'docs/release-092-beta-notes.md'
# Never replace a published version. An interrupted draft may only be resumed for this exact commit.
releases = json.loads(call('gh', 'api', '--paginate', '--slurp', 'repos/' + repository + '/releases?per_page=100'))
existing = [r for page in releases for r in page if r['tag_name'] == tag]
if existing:
    require(len(existing) == 1 and existing[0]['draft'] and existing[0]['target_commitish'] == source,
            'Release already exists for this version')
    rid = existing[0]['id']
else:
    payload = dict(tag_name=tag, target_commitish=source, draft=True, prerelease=True,
                   name='TRASC Android Beta 0.9.2 — Move and swap whole stacks on the second screen', body=Path(notes).read_text())
    request = dist / 'draft.json'
    request.write_text(json.dumps(payload))
    rid = json.loads(call('gh', 'api', '--method', 'POST', 'repos/' + repository + '/releases',
                          '--input', request))['id']
require(isinstance(rid, int), 'Expected draft release ID')
rid = str(rid)
call('gh', 'release', 'upload', tag, *assets, '--clobber')


def verify_release(draft):
    for delay in (0, 2, 4, 8):
        time.sleep(delay)
        release = api('releases/' + rid)
        actual = {asset['name']: (asset['size'], asset['digest']) for asset in release['assets']}
        if (release['draft'] == draft and release['prerelease'] and release['tag_name'] == tag
                and release['target_commitish'] == source and expected == actual):
            return release
    raise SystemExit('Release assets or target differ from signed build')


verify_release(True)
require(api('git/ref/heads/main')['object']['sha'] == source, 'Main advanced during upload')
call('gh', 'release', 'edit', tag, '--draft=false', '--prerelease', '--latest=false', '--notes-file', notes)
published = verify_release(False)
require(api('git/ref/tags/' + tag)['object']['sha'] == source, 'Unexpected tag target')
url = next(asset['browser_download_url'] for asset in published['assets'] if asset['name'] == apk.name)
with tempfile.TemporaryDirectory() as tmp:
    copy = Path(tmp) / apk.name
    call('curl', '-fsSL', '--retry', '4', '--retry-all-errors', url, '-o', copy)
    require(sha(copy) == sha(apk), 'Public APK checksum mismatch')
print('Verified public download', url, sha(apk), flush=True)
