"""Download a successful exact build; allow only its public signature afterward."""
import json
import os
from pathlib import Path
import subprocess

recipe = json.loads(Path('docs/offline-signature-071.json').read_text())
repo = os.environ['GITHUB_REPOSITORY']
assert repo == 'Russianranger/trasc-server-android'
assert os.environ['GITHUB_REF'] == 'refs/heads/main'
def api(path):
    return json.loads(subprocess.check_output(['gh','api','repos/'+repo+'/'+path]))
run = api('actions/runs/'+str(recipe['build_run']))
assert run['head_sha'] == recipe['build_commit'] and run['conclusion'] == 'success'
assert run['event'] == 'push' and run['path'] == '.github/workflows/release-beta-071.yml'
assert run['head_repository']['full_name'] == repo
jobs = api('actions/runs/'+str(recipe['build_run'])+'/jobs')['jobs']
for name in ('regression','test-apk','fresh-install'):
    assert any(j['name'] == name and j['conclusion'] == 'success' for j in jobs), name
subprocess.run(['git','merge-base','--is-ancestor',recipe['build_commit'],os.environ['GITHUB_SHA']], check=True)
changes = subprocess.check_output(['git','diff','--name-only',recipe['build_commit'],os.environ['GITHUB_SHA']], text=True).splitlines()
assert changes == ['docs/offline-signature-071.json'], changes
subprocess.run(['gh','run','download',str(recipe['build_run']),'--name','beta-071-unsigned-candidate','--dir','dist'],check=True)
