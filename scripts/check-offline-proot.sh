#!/usr/bin/env bash
# Exercise the production compiler wrapper under the launcher's ARM64 PRoot configuration.
set -euo pipefail
repo_root="$(cd "$(dirname "$0")/.." && pwd)"
case "$(uname -m)" in aarch64|arm64) ;; *) echo 'A native ARM64 Linux runner is required' >&2; exit 2 ;; esac
work="$(mktemp -d "${RUNNER_TEMP:-/tmp}/trasc-offline-proot.XXXXXX")"
trap 'rm -rf "$work"' EXIT

# Acquire the exact installer outside the isolated compiler process.
python3 - "$repo_root/app/src/main/assets/server-runtime-lock.json" "$work/runtime.tar.gz" <<'PY'
import hashlib
import json
from pathlib import Path
import subprocess
import sys

lock, output = map(Path, sys.argv[1:])
image = json.loads(lock.read_text())['archives']['traditional']
subprocess.run(['curl','--fail','--location','--retry','3',image['url'],'--output',str(output)],check=True)
with output.open('rb') as archive:
    assert output.stat().st_size == image['bytes']
    assert hashlib.file_digest(archive,'sha256').hexdigest() == image['sha256']
print('Verified runtime', image['version'], image['sha256'])
PY
bash "$repo_root/scripts/build-host-proot.sh" "$work/proot"
mkdir -p "$work/classes" "$work/tmp" "$work/guest-work"
javac -d "$work/classes" "$repo_root/tests/java/android/system/Os.java" \
    "$repo_root/app/src/main/java/io/github/russianranger/trasc/TarExtractor.java" \
    "$repo_root/tests/java/io/github/russianranger/trasc/ExtractRuntimeHost.java"
java -cp "$work/classes" io.github.russianranger.trasc.ExtractRuntimeHost "$work/runtime.tar.gz" "$work/root"
mkdir -p "$work/root/work" "$work/root/opt/trasc" "$work/root/tests" "$work/root/tmp"
export PROOT_NO_SECCOMP=1 PROOT_LOADER="$work/proot/src/loader/loader" PROOT_TMP_DIR="$work/tmp"
timeout 300 "$work/proot/src/proot" --kill-on-exit -0 -r "$work/root" \
    -b /dev -b /proc -b "$work/guest-work:/work" -b "$repo_root/backend:/opt/trasc" \
    -b "$repo_root/tests:/tests" -b "$work/tmp:/tmp" -w /work \
    /usr/bin/env -i HOME=/root USER=root PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin \
    LANG=C.UTF-8 TMPDIR=/tmp PYTHONUNBUFFERED=1 /usr/bin/python3 /tests/integration_offline_proot.py
