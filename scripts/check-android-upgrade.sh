#!/usr/bin/env bash
# Run only on the disposable x86_64 emulator allocated by launcher-beta.yml.
set -euo pipefail
test "$(adb shell getprop ro.kernel.qemu | tr -d '\r')" = 1
baseline="${RUNNER_TEMP:?}/upgrade-previous/app/build/outputs/apk/debug/app-debug.apk"
candidate=app/build/outputs/apk/debug/app-debug.apk
instrument=app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk
package=io.github.russianranger.trasc.release
runner="$package.test/io.github.russianranger.trasc.FocusInstrumentation"
test -s "$baseline" && test -s "$candidate" && test -s "$instrument"
phase() {
    local log="$RUNNER_TEMP/world-upgrade-$1.log"
    timeout 70 adb shell am instrument -w -e upgradePhase "$1" "$runner" | tee "$log"
    grep -F "PASS named world upgrade $1 on " "$log"
}
timeout 40 adb install -g "$baseline"
timeout 40 adb install "$instrument"
phase seed
fixture="$RUNNER_TEMP/upgrade-move-fixture"
mkdir -p "$fixture/server/bin"
deployed=files/profiles/world1/work/server/bin
adb exec-out run-as "$package" cat "$deployed/zone" > "$fixture/server/bin/zone"
# Generate the prior release's actual receipt for these disposable zone bytes.
PYTHONPATH="$RUNNER_TEMP/upgrade-previous/backend" python3 - "$fixture" <<'OLDRECEIPT'
import hashlib, json, sys
from pathlib import Path
import inventory_bridge
folder = Path(sys.argv[1]) / 'server/bin'
receipt = {'inventory_bridge': inventory_bridge.metadata('custom'),
           'zone_sha256': hashlib.sha256((folder/'zone').read_bytes()).hexdigest()}
(folder/'build-info.json').write_text(json.dumps(receipt))
OLDRECEIPT
adb shell -T run-as "$package" tee "$deployed/build-info.json" < "$fixture/server/bin/build-info.json" > /dev/null
timeout 40 adb install -r -g "$candidate"
phase verify
restored="$RUNNER_TEMP/upgraded-move-fixture"
mkdir -p "$restored/server/bin"
for file in zone build-info.json; do
    adb exec-out run-as "$package" cat "$deployed/$file" > "$restored/server/bin/$file"
    cmp "$fixture/server/bin/$file" "$restored/server/bin/$file"
done
PYTHONPATH="$PWD/backend" python3 - "$restored" <<'NEWRECEIPT'
from pathlib import Path
import sys
from types import SimpleNamespace
import inventory_bridge
assert inventory_bridge.deployed(SimpleNamespace(profile='custom', work=Path(sys.argv[1])))
print('PASS upgraded launcher recognizes the prior inventory-move receipt and zone hash')
NEWRECEIPT
# The following first-visit focus tests require an empty emulator sandbox.
adb shell pm clear "$package" | grep -F Success
# pm clear also resets runtime grants. The focus test needs the same notification
# permission as its original install -g so a system dialog cannot take focus.
adb shell pm grant "$package" android.permission.POST_NOTIFICATIONS
