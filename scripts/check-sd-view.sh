#!/bin/bash
set -euo pipefail
base=$(mktemp -d)
trap 'rm -rf "$base"' EXIT
export TRASC_SD_BUILD=1
bash scripts/build-host-proot.sh "$base/pr"
mkdir -p "$base"/{work,card,empty/client}
python3 - "$base" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1])
with (p/'table').open('w') as out:
    print("TRASC1 3000", file=out)
    for i in range(3000):
        local=p/'work'/f'zone {i}.s3d'
        remote=p/'card'/local.name
        local.write_bytes(b'stub')
        remote.write_bytes((str(i)+' contents').encode())
        print(local, remote, sep='\t', file=out)
PY
export TRASC_SD_TABLE="$base/table" PROOT_LOADER="$base/pr/src/loader/loader"
for compat in auto compat; do
  if [[ $compat == compat ]]; then export PROOT_NO_SECCOMP=1; fi
  "$base/pr/src/proot" -0 --sysvipc -b "$base/work:/client" -w /client /usr/bin/python3 - <<'PY'
import os, pathlib, mmap, errno
p=pathlib.Path("zone 2411.s3d")
assert len(list(pathlib.Path('.').glob('*.s3d'))) == 3000
assert not os.access(p,os.W_OK)
assert p.read_bytes()==b'2411 contents' and p.stat().st_size==13
assert (pathlib.Path('/client')/p).read_bytes()==b'2411 contents'
fd=os.open('.',os.O_DIRECTORY)
with os.fdopen(os.open(p,os.O_RDONLY,dir_fd=fd),'rb') as f:
    with mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as m: assert m[0:4]==b'2411'
for op in (lambda:p.write_bytes(b'bad'),lambda:p.open('r+b'),lambda:p.unlink(),lambda:p.rename('other'),lambda:os.truncate(p,1)):
    try: op()
    except OSError as e: assert e.errno in (errno.EROFS,errno.EACCES,errno.EPERM), e
    else: raise AssertionError("write allowed")
pathlib.Path('local.ini').write_bytes(b'private')
PY
  test "$(cat "$base/card/zone 2411.s3d")" = '2411 contents'
  test "$(cat "$base/work/zone 2411.s3d")" = stub
  test "$(cat "$base/work/local.ini")" = private
done
if [[ ${CHECK_SD_WINE:-0} == 1 ]]; then
  sudo apt-get install -y --no-install-recommends wine64 gcc-mingw-w64-x86-64-posix
  x86_64-w64-mingw32-gcc -O2 -Wall -Werror tests/sd_wine.c -o "$base/work/fixture.exe"
  export WINEPREFIX="$base/prefix" WINEDEBUG=-all WINEDLLOVERRIDES='mscoree,mshtml='
  /usr/lib/wine/wine64 wineboot -u
  server=/usr/lib/wine/wineserver; if [[ ! -x "$server" ]]; then server=/usr/lib/wine/wineserver64; fi; "$server" -w
  timeout 110 "$base/pr/src/proot" -0 --sysvipc -b "$base/work:/client" -w /client /usr/lib/wine/wine64 /client/fixture.exe
  test "$(cat "$base/work/win-settings.ini")" = new
  test "$(cat "$base/card/zone 2411.s3d")" = '2411 contents'
fi
