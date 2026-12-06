#!/usr/bin/env bash
# Disposable hosted GitHub runner only; never run against an owner's device.
set -euo pipefail
cd "$(dirname "$0")/.."
test "${GITHUB_ACTIONS:-}" = true
test "$(uname -m)" = x86_64
test -c /dev/kvm
sudo chown "$(id -u):$(id -g)" /dev/kvm
test -r /dev/kvm && test -w /dev/kvm
sdkmanager 'emulator' 'system-images;android-35;google_apis;x86_64'
printf 'no\n' | avdmanager create avd --force --name kot-qualification --package 'system-images;android-35;google_apis;x86_64'
export ANDROID_SERIAL=emulator-5554
emulator="$ANDROID_HOME/emulator/emulator"
"$emulator" -accel-check
"$emulator" -avd kot-qualification -port 5554 -no-window -no-audio -no-boot-anim -no-snapshot -gpu swiftshader_indirect -accel on -memory 2048 -cores 2 > "$RUNNER_TEMP/kot-emulator.log" 2>&1 &
emulator_pid=$!
cleanup() {
  rc=$?
  if (( rc != 0 )); then tail -n 100 "$RUNNER_TEMP/kot-emulator.log" || true; fi
  timeout 20 adb emu kill || true
  kill "$emulator_pid" 2>/dev/null || true
  wait "$emulator_pid" 2>/dev/null || true
}
trap cleanup EXIT
timeout 180 adb wait-for-device
booted=false
for _ in $(seq 1 60); do
  kill -0 "$emulator_pid"
  if [[ "$(timeout 8 adb shell getprop sys.boot_completed | tr -d '\r')" == 1 ]]; then booted=true; break; fi
  sleep 5
done
test "$booted" = true
timeout 20 adb shell wm dismiss-keyguard
adb shell getprop ro.build.version.sdk | tr -d '\r' | grep -x 35
app=mobile/android/app/build/outputs/apk/debug/app-debug.apk
test_apk=mobile/android/app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk
test -f "$app" && test -f "$test_apk"
timeout 120 adb install "$app"
timeout 120 adb install -t "$test_apk"
timeout 240 adb shell am instrument -w -e kotSynthetic 1 \
  -e class org.kidontrack.app.NativeAuthResponseDeviceTest,org.kidontrack.app.NativeSignedSetupDeviceTest \
  org.kidontrack.app.test/androidx.test.runner.AndroidJUnitRunner | tee "$RUNNER_TEMP/kot-android-instrumentation.txt"
python3 tests/check_android_instrumentation.py "$RUNNER_TEMP/kot-android-instrumentation.txt" --count 4
