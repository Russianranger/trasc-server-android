#!/usr/bin/env bash
# Exercise the production compiler wrapper under the launcher's ARM64 PRoot configuration.
set -euo pipefail
repo_root="$(cd "$(dirname "$0")/.." && pwd)"
case "$(uname -m)" in aarch64|arm64) ;; *) echo 'A native ARM64 Linux runner is required' >&2; exit 2 ;; esac
work="$(mktemp -d "${RUNNER_TEMP:-/tmp}/trasc-offline-proot.XXXXXX")"
trap 'rm -rf "$work"' EXIT

# Acquire the exact installer outside the isolated compiler process.
python3 "$repo_root/scripts/fetch-release-runtime.py" traditional "$work/runtime.tar.gz"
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
