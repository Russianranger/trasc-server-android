#!/usr/bin/env bash
# Native Linux host build of the same patched Termux PRoot used by the launcher.
set -euo pipefail
repo_root="$(cd "$(dirname "$0")/.." && pwd)"
proot_dir="${1:?Pass a directory for the PRoot checkout}"
mkdir -p "$(dirname "$proot_dir")"
sudo apt-get update
sudo apt-get install -y build-essential libtalloc-dev gawk
if [ ! -d "$proot_dir/.git" ]; then
    git clone https://github.com/termux/proot.git "$proot_dir"
fi
git -C "$proot_dir" checkout 7266fb3e8516535682f5a9c8f3a7e70f6506eddb
for patch_file in proot-acceleration.patch proot-sysvipc.patch; do
    if git -C "$proot_dir" apply --check "$repo_root/native/$patch_file"; then
        git -C "$proot_dir" apply "$repo_root/native/$patch_file"
    else
        git -C "$proot_dir" apply --reverse --check "$repo_root/native/$patch_file"
    fi
done
python3 - "$proot_dir/src/extension/ashmem_memfd/ashmem_memfd.c" <<'PY'
from pathlib import Path
import sys
path = Path(sys.argv[1])
text = path.read_text()
if '#include <string.h>' not in text:
    path.write_text('#include <string.h>\n' + text)
PY
if [[ ${TRASC_SD_BUILD:-0} == 1 ]]; then python3 "$repo_root/scripts/enable-sd-view.py" "$proot_dir"; fi
make -C "$proot_dir/src" -j2 PROOT_UNBUNDLE_LOADER=/unused HAS_LOADER_32BIT=
