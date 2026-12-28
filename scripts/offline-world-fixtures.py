"""Fetch the pinned inputs for one ARM64 qualification; compilation runs in another container."""
import hashlib
import json
import subprocess
import sys
import urllib.request
import time
import zipfile
from pathlib import Path
import shutil


def fetch(url, target, digest=None):
    for attempt in range(5):
        try:
            with urllib.request.urlopen(url, timeout=180) as src, target.open('wb') as dst:
                shutil.copyfileobj(src, dst, 1024*1024)
            break
        except urllib.error.HTTPError as error:
            if attempt == 4 or error.code not in (429,500,502,503,504):
                raise
            time.sleep(3 * 2**attempt)
    if digest:
        with target.open('rb') as src:
            assert hashlib.file_digest(src, 'sha256').hexdigest() == digest, target.name


family = sys.argv[1]
out = Path('offline-ci/fixtures')
out.mkdir(parents=True, exist_ok=True)
if family == 'template-traditional':
    # The launcher fetches the example's PEQ and quest archives itself. Keep
    # this path independent of the legacy downloader to qualify those URLs.
    shutil.copyfile('docs/templates/traditional-peq.json', out/'template.json')
lock = json.loads(Path('app/src/main/assets/server-runtime-lock.json').read_text())['archives']
runtime = lock['traditional' if family in ('takp', 'template-traditional') else family]
fetch(runtime['url'], out.parent/'runtime.tar.gz', runtime['sha256'])
if family == 'takp':
    fetch('https://codeload.github.com/Russianranger/queststakp/zip/f43d4fcfa89fecd76b5ac3fb5096f8d658a6c65f', out/'quests.zip')
    maps = 'https://raw.githubusercontent.com/Russianranger/Mapstakp/95cb9322b853e7ec2f67158b87442286315042eb/'
    with zipfile.ZipFile(out/'maps.zip', 'w', zipfile.ZIP_DEFLATED) as z:
        for zone in ('qeynos.map', 'paineel.map'):
            fetch(maps+zone, out/zone)
            z.write(out/zone, zone)
else:
    fetch('https://raw.githubusercontent.com/Russianranger/eqemu-maps/c73d6452bac7397b892091a82eebcaa4a1675084/base/poknowledge.map',
          out/'poknowledge.map', '794b618d86852b47bd593424129aaf34eee326e5e3fec7290aeeb0e32bc41d20')
    with zipfile.ZipFile(out/'maps.zip', 'w', zipfile.ZIP_DEFLATED) as z:
        z.write(out/'poknowledge.map', 'maps/base/poknowledge.map')
    if family == 'traditional':
        # Use the same client as the qualified Traditional runtime workflow.
        # The archive service can return 403 when accessed through urllib.
        subprocess.run(['curl', '--fail', '--location', '--retry', '3', '--retry-all-errors',
                        '--max-time', '180', '--output', out/'peq.zip',
                        'https://db.eqemu.dev/api/v1/dump/archive/peq-1759046415.zip'], check=True)
        with (out/'peq.zip').open('rb') as archive:
            if hashlib.file_digest(archive, 'sha256').hexdigest() != 'ac8649f23d2c3aea2cade138dfe10d46d1b21ad1a80d08ca95f5434fab7f218d':
                raise ValueError('The pinned PEQ database fixture checksum differs')
        fetch('https://codeload.github.com/ProjectEQ/projecteqquests/zip/2124cc0f069f05f5b90916162fb2ffa430a531bf',
              out/'quests.zip','a964618fecea89053265c8f21fabbb7404a0261d43662f4171f09ba0cca1c7f7')
    elif family == 'custom':
        release = json.loads(Path('backend/matched-release.json').read_text())
        fetch(release['url'], out/'matched.tar.gz', release['sha256'])
        fetch('https://raw.githubusercontent.com/Russianranger/Triptych-Triumvirate/8f6ca0795f424a7b4eab750ff38fc6473d48375c/Release-NMS-Server/database/release-peq.zip',
              out/'seed.zip','4ed5c2f19f7cd1553ca6bdcc1b71ee766e9eb7acc273d806d3710542c0f2442e')
