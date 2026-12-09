#!/usr/bin/env bash
set -euo pipefail

work="${RUNNER_TEMP:-${TMPDIR:-/tmp}}/hailstone-startup"
mkdir -p "$work/wine" "$work/client"
cd "$work"
wine_url='https://github.com/Kron4ek/Wine-Builds/releases/download/10.0/wine-10.0-amd64-wow64.tar.xz'
client_url='https://github.com/projecthailstone/hailstone-client/releases/download/v0.7.5-beta/hailstone-0.7.5-beta-windows-x64.zip'
curl --fail --location --retry 3 "$wine_url" -o wine.tar.xz
curl --fail --location --retry 3 "$client_url" -o hailstone.zip
sha256sum -c <<'DIGESTS'
aeebbbf239e548f0136f1cd72a2e109dd9a572a8f703da3c09fa40d74d5c255f  wine.tar.xz
e870f61923c90ed3216856777105b5d99e15580baceb9d322da795c15085e066  hailstone.zip
DIGESTS
tar -xJf wine.tar.xz -C wine --strip-components=1
unzip -oq hailstone.zip -d client

export WINEARCH=win64 WINEPREFIX="$work/prefix"
export WINEDLLOVERRIDES='winemenubuilder,mscoree,mshtml,winegstreamer='
export WINEDEBUG='-all,err+all'
trap '"$work/wine/bin/wineserver" -k || true' EXIT
cd client
# This executes the release binary, resolving SDL and the C++ runtime in the
# same Wine distribution as Android. Help needs neither a game install nor a login.
if ! timeout 150 "$work/wine/bin/wine" "$PWD/hailstone.exe" --help > "$work/windows-help.log" 2>&1; then
    tail -50 "$work/windows-help.log"
    exit 1
fi
grep -F 'usage: hailstone [options]' "$work/windows-help.log"
grep -F -- '--game-dir DIR' "$work/windows-help.log"

# The upstream demo exercises its renderer and packaged shaders without any EQ
# data. Hardware Vulkan remains a separate on-device qualification.
shopt -s nullglob
software_icds=(/usr/share/vulkan/icd.d/lvp_icd*.json)
if (( ${#software_icds[@]} == 0 )); then
    echo "No Mesa software Vulkan manifest was installed for the login demo." >&2
    exit 1
fi
export VK_DRIVER_FILES="${software_icds[0]}" VK_ICD_FILENAMES="${software_icds[0]}"
vulkaninfo --summary > "$work/vulkan-device.log" 2>&1
grep -E 'deviceName|apiVersion|driverInfo' "$work/vulkan-device.log"
screen="$WINEPREFIX/drive_c/hailstone-login.png"
rm -f "$screen"
# Even the no-zone demo constructs a GameDir in 0.7.5-beta. Give it an
# existing empty directory; only zone rendering needs real game files.
mkdir -p "$WINEPREFIX/drive_c/empty-game-dir"
demo_rc=0
timeout 120 "$work/wine/bin/wine" "$PWD/hailstone.exe" --game-dir 'C:\empty-game-dir' --ui-demo login --frames 5 \
    --screenshot 'C:\hailstone-login.png' > "$work/windows-demo.log" 2>&1 || demo_rc=$?
# Wine GUI errors can reach the client's own file instead of stderr.
while IFS= read -r -d '' log; do tail -80 "$log" >> "$work/windows-demo.log"; done \
    < <(find "$PWD" -type f -iname 'hailstone.log' -print0)
if [[ $demo_rc == 0 && -f $screen ]]; then
    python3 - "$screen" <<'PY'
import struct
import sys
from pathlib import Path

data = Path(sys.argv[1]).read_bytes()
if (data[:8] != b'\x89PNG\r\n\x1a\n' or data[12:16] != b'IHDR'
        or b'IDAT' not in data or data[-8:-4] != b'IEND'):
    raise SystemExit('The Hailstone screenshot is incomplete')
width, height = struct.unpack('>II', data[16:24])
if min(width, height) < 64:
    raise SystemExit(f'Unexpected Hailstone demo dimensions {width} x {height}')
print(f'Hailstone login demo rendered {width} x {height} PNG with Wine and Mesa software Vulkan.')
PY
else
    tail -60 "$work/windows-demo.log"
    if grep -Ei 'no usable GPU|Vulkan found no GPU|no suitable (GPU|Vulkan)|no compatible Vulkan|VK_ERROR_(FEATURE_NOT_PRESENT|INCOMPATIBLE_DRIVER)' "$work/windows-demo.log"; then
        echo "::warning::Hailstone started, but the software Vulkan device did not qualify for the login demo. See windows-demo.log."
    else
        echo "Hailstone did not render its login demo (exit $demo_rc)." >&2
        exit 1
    fi
fi
