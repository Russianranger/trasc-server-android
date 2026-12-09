"""Fetch the same ARM64 installer that the release APK checks before installation."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

parser = argparse.ArgumentParser()
parser.add_argument('family', choices=['custom', 'traditional', 'takp'])
parser.add_argument('destination', type=Path)
args = parser.parse_args()
catalog = Path(__file__).resolve().parents[1] / 'app/src/main/assets/server-runtime-lock.json'
image = json.loads(catalog.read_text())['archives']['traditional' if args.family == 'takp' else args.family]
subprocess.run(['curl', '--fail', '--location', '--retry', '3', '--output', str(args.destination), image['url']], check=True)
with args.destination.open('rb') as stream:
    if args.destination.stat().st_size != image['bytes'] or hashlib.file_digest(stream, 'sha256').hexdigest() != image['sha256']:
        raise ValueError('Runtime archive does not match the release lock')
print('Verified runtime', image['version'], image['sha256'], flush=True)
