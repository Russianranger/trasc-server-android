"""Verify permanent signing and finalize the qualified release manifest."""
import hashlib
import json
import os
from pathlib import Path
import re
import zipfile

root = Path('dist')
sha = lambda p: hashlib.file_digest(p.open('rb'), 'sha256').hexdigest()
recipe = json.loads(Path('docs/offline-signature-071.json').read_text())
identity = json.loads(Path('docs/release-signing.json').read_text())
for key in ('application_id','certificate_sha256'):
    assert recipe[key] == identity[key]
assert identity['certificate_sha256'] == Path('docs/release-signing.sha256').read_text().strip()
expected = json.loads((root/'expected-assets.json').read_text())
for name, info in expected.items():
    if name == 'apk-signing.txt':
        continue  # Replaced by the standard apksigner verification report.
    p = root/name
    assert p.stat().st_size == info['size'] and 'sha256:'+sha(p) == info['digest'], name
manifest = json.loads((root/'release-build.json').read_text())
assert manifest['commit'] == recipe['build_commit'] and manifest['build_run'] == recipe['build_run']
assert manifest['unsigned_candidate'] and manifest['sha256'] == recipe['unsigned_sha256']
report = (root/'apk-signing.txt').read_text()
assert re.search(r'Signer #1 certificate SHA-256 digest: ([0-9a-f]{64})',report)[1] == identity['certificate_sha256']
assert 'Verified using v2 scheme (APK Signature Scheme v2): true' in report
badging = (root/'apk-badging.txt').read_text()
assert "package: name='"+identity['application_id']+"' versionCode='93' versionName='0.7.1-beta'" in badging
apk = root/'trasc-server-android-beta-0.7.1.apk'
assert sha(apk) == recipe['signed_sha256']
with zipfile.ZipFile(apk) as archive:
    assert archive.read('assets/matched-release.json') == (root/'matched-release.json').read_bytes()
manifest.update(file=apk.name,sha256=sha(apk),bytes=apk.stat().st_size,unsigned_candidate=False,
                signing_certificate_sha256=identity['certificate_sha256'],publication_commit=os.environ['GITHUB_SHA'])
(root/'release-build.json').write_text(json.dumps(manifest,indent=2)+'\n')
names = [apk.name if name == 'trasc-server-android-beta-0.7.1-UNSIGNED.apk' else name for name in expected]
(root/'expected-assets.json').write_text(json.dumps({name:{'size':(root/name).stat().st_size,'digest':'sha256:'+sha(root/name)} for name in names},indent=2)+'\n')
