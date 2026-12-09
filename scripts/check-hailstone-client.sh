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
