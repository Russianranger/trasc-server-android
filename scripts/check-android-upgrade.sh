#!/usr/bin/env bash
# Run only on the disposable x86_64 emulator allocated by launcher-beta.yml.
set -euo pipefail
test "$(adb shell getprop ro.kernel.qemu | tr -d '\r')" = 1
baseline="${RUNNER_TEMP:?}/upgrade-0100/app/build/outputs/apk/debug/app-debug.apk"
candidate=app/build/outputs/apk/debug/app-debug.apk
instrument=app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk
package=io.github.russianranger.trasc.release
runner="$package.test/io.github.russianranger.trasc.WorldUpgradeInstrumentation"
test -s "$baseline" && test -s "$candidate" && test -s "$instrument"
phase() {
    local log="$RUNNER_TEMP/world-upgrade-$1.log"
    timeout 70 adb shell am instrument -w -e phase "$1" "$runner" | tee "$log"
    grep -F "PASS named world upgrade $1 on " "$log"
}
timeout 40 adb install -g "$baseline"
timeout 40 adb install "$instrument"
phase seed
timeout 40 adb install -r -g "$candidate"
phase verify
# The following first-visit focus tests require an empty emulator sandbox.
adb shell pm clear "$package" | grep -F Success
