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
tag = 'v0.12.0-beta'
source = os.environ['GITHUB_SHA']
require(os.environ['GITHUB_REPOSITORY'] == repository
        and os.environ['GITHUB_REF'] == 'refs/heads/main'
        and os.environ['GITHUB_EVENT_NAME'] == 'push', 'Expected a main push')
tools = Path(os.environ['ANDROID_HOME']) / 'build-tools/35.0.0'
identity = json.loads(Path('docs/release-signing.json').read_text())
proof = Path('docs/offline-signature-0120.json')
recipe = json.loads(proof.read_text())
build = recipe['build_commit']
run_id = int(recipe['build_run'])
run = api(f'actions/runs/{run_id}')
require(run['head_sha'] == build and run['conclusion'] == 'success'
        and run['path'] == '.github/workflows/launcher-beta.yml'
        and run['head_repository']['full_name'] == repository
        and run['event'] == 'push' and run['head_branch'] == 'feature/world-templates-0120',
        'The APK must come from the reviewed launcher branch and passing workflow')
jobs = api(f'actions/runs/{run_id}/jobs')['jobs']
require({job['name'] for job in jobs if job['conclusion'] == 'success'}
        == {'apk', 'regression', 'android-focus', 'zone-custom', 'zone-traditional', 'proot-offline', 'hailstone-smoke', *(f'browser ({i})' for i in range(4))}, 'Incomplete test run')
offline_id = 48473393276
offline = api(f'actions/runs/{offline_id}')
require(offline['conclusion'] == 'success'
        and offline['path'] == '.github/workflows/offline-worlds.yml'
        and offline['head_repository']['full_name'] == repository and offline['head_branch'] == 'feature/world-templates-0120',
        'Offline end-to-end qualification is required')
cold_jobs = api(f'actions/runs/{offline_id}/jobs')['jobs']
require({j['name'] for j in cold_jobs if j['conclusion'] == 'success'} ==
        {f'world ({f})' for f in ('custom','traditional','takp','template-traditional')}, 'Incomplete offline build qualification')
# The ARM64 jobs consume these tracked inputs. Browser or Android-only fixes
# may reuse a successful qualification of identical inputs from an ancestor.
cold_inputs = (
    '.github/workflows/offline-worlds.yml', 'backend', 'runtime',
    'app/src/main/assets/server-runtime-lock.json', 'docs/templates/traditional-peq.json',
    'scripts/offline-world-fixtures.py', 'tests/qualify_offline_world.py',
    'tests/qualify_template_world.py', 'tests/integration_traditional_runtime.py',
)
call('git', 'merge-base', '--is-ancestor', offline['head_sha'], build)
call('git', 'diff', '--exit-code', offline['head_sha'], build, '--', *cold_inputs)
call('git', 'merge-base', '--is-ancestor', build, source)
changes = set(call('git', 'diff', '--name-only', build, source).splitlines())
require(changes <= {str(proof), 'scripts/publish-launcher-beta.py', '.github/workflows/publish-launcher-beta.yml',
                    'docs/release-0120-beta-notes.md'}, 'Sources changed after qualification')
require(api('git/ref/heads/main')['object']['sha'] == source, 'Main advanced')
dist = Path('dist')
call('gh', 'run', 'download', str(run_id), '--name', 'launcher-beta-unsigned', '--dir', dist)
require((dist / 'launcher-commit.txt').read_text().strip() == build, 'Wrong build receipt')
apk = dist / 'trasc-server-android-beta-0.12.0.apk'
unsigned = dist / 'trasc-server-android-beta-0.12.0-unsigned.apk'
print(call(sys.executable, 'scripts/apk-offline-signature.py', 'apply', '--unsigned', unsigned,
           '--signed', apk, '--recipe', proof))
signature = inspect(apk, '0.12.0-beta', 104)
require(sha(apk) == recipe['signed_sha256'], 'Signed bytes changed')
receipt = dist / 'native-reuse.json'
for candidate in [apk, dist / 'previous.apk']:
    if candidate != apk:
        previous = api('releases/tags/v0.11.0-beta')
        matches = [asset for asset in previous['assets'] if asset['name'].lower().endswith('.apk')]
        require(len(matches) == 1, 'Expected one previously published beta APK')
        call('curl', '-fsSL', '--retry', '3', matches[0]['browser_download_url'], '-o', candidate)
        inspect(candidate, '0.11.0-beta', 103)
    print(call(sys.executable, 'scripts/reuse-launcher-native.py', 'verify',
               '--apk', candidate, '--receipt', receipt))

(dist / 'apk-signing.txt').write_text(signature + '\n')
template = Path('docs/templates/traditional-peq.json')
(dist / 'SHA256SUMS').write_text(''.join(f'{sha(asset)}  {asset.name}\n' for asset in (apk, template)))
(dist / 'release-build.json').write_text(json.dumps(dict(
    file=apk.name, version='0.12.0-beta', version_code=104, application_id=identity['application_id'],
    commit=build, publication_commit=source, run_id=run_id, offline_worlds_run_id=offline_id,
    offline_worlds_commit=offline['head_sha'], sha256=sha(apk),
    example_template=dict(file=template.name, sha256=sha(template)),
    signing_certificate_sha256=identity['certificate_sha256']), indent=2) + '\n')
require(json.loads(template.read_text()).get('version') == 2, 'Missing version 2 example template')
assets = [apk, dist / 'SHA256SUMS', dist / 'release-build.json', dist / 'apk-signing.txt', receipt, template]
preview = dist / 'template-preview'
images = {'template-review.png': (2, 'b9f382c9923c32420598ad2def2efb8235a31c37ce5550e700168f3d3c55c2cf'), 'template-requirements.png': (2, '416a85711e19d02c9fc0c3520fe8ee671166e1e5f9763cc68d1505b6e56bcb8c')}
for image, (shard, digest) in images.items():
    directory = preview / str(shard)
    if not directory.is_dir():
        call('gh', 'run', 'download', str(run_id), '--name', f'launcher-beta-browser-reports-{shard}', '--dir', directory)
    require(sha(directory / image) == digest, 'Template preview differs from qualification')
    assets.append(directory / image)
expected = {p.name: (p.stat().st_size, 'sha256:' + sha(p)) for p in assets}
notes = 'docs/release-0120-beta-notes.md'
# Never replace a published version. An interrupted draft may only be resumed for this exact commit.
releases = json.loads(call('gh', 'api', '--paginate', '--slurp', 'repos/' + repository + '/releases?per_page=100'))
existing = [r for page in releases for r in page if r['tag_name'] == tag]
if existing:
    require(len(existing) == 1 and existing[0]['draft'] and existing[0]['target_commitish'] == source,
            'Release already exists for this version')
    rid = existing[0]['id']
else:
    payload = dict(tag_name=tag, target_commitish=source, draft=True, prerelease=True,
                   name='TRASC Android Beta 0.12.0 — Portable world templates', body=Path(notes).read_text())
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
for artifact in (apk, template):
    url = next(asset['browser_download_url'] for asset in published['assets'] if asset['name'] == artifact.name)
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / artifact.name
        call('curl', '-fsSL', '--retry', '4', '--retry-all-errors', url, '-o', copy)
        require(sha(copy) == sha(artifact), 'Public download checksum mismatch: ' + artifact.name)
    print('Verified public download', url, sha(artifact), flush=True)
