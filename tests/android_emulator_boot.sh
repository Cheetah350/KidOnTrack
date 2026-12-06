# Sourced by the disposable Android CI runner. No device or SDK actions on source.
prepare_avd() {
  local name=$1 emulator=$2 work
  work=$(mktemp -d "${RUNNER_TEMP:?}/kot-android.XXXXXX") || return 1
  # Keep modern SDK tools and the emulator on the same isolated AVD registry.
  unset ANDROID_SDK_HOME
  export ANDROID_USER_HOME="$work/.android"
  export ANDROID_EMULATOR_HOME="$ANDROID_USER_HOME"
  export ANDROID_AVD_HOME="$ANDROID_USER_HOME/avd"
  mkdir -p "$ANDROID_AVD_HOME" || return 1
  printf 'no\n' | avdmanager create avd --force --name "$name" \
    --package 'system-images;android-35;google_apis;x86_64' \
    --path "$ANDROID_AVD_HOME/$name.avd" || return 1
  if [[ ! -s "$ANDROID_AVD_HOME/$name.ini" || ! -s "$ANDROID_AVD_HOME/$name.avd/config.ini" ]] ||
      ! grep -Fxq "path=$ANDROID_AVD_HOME/$name.avd" "$ANDROID_AVD_HOME/$name.ini"; then
    echo 'AVD creation did not publish the expected registry and configuration' >&2
    return 1
  fi
  local listed
  listed=$("$emulator" -list-avds) || return 1
  printf 'AVDs visible to emulator:\n%s\n' "$listed"
  grep -Fxq "$name" <<< "$listed" || { echo 'Created AVD not visible to emulator' >&2; return 1; }
}

wait_for_emulator_boot() {
  local pid=$1 limit=$2 state deadline=$((SECONDS + $2))
  while (( SECONDS < deadline )); do
    if ! kill -0 "$pid" 2>/dev/null; then
      echo 'Emulator exited before Android boot completed' >&2
      return 1
    fi
    if state=$(timeout 8 adb shell getprop sys.boot_completed 2>/dev/null) &&
        [[ "${state//$'\r'/}" == 1 ]]; then
      kill -0 "$pid" 2>/dev/null || { echo 'Emulator exited during boot check' >&2; return 1; }
      echo 'Android boot completed'
      return 0
    fi
    sleep 3
  done
  echo "Android did not boot within ${limit}s" >&2
  return 1
}

# The emulator may acknowledge adb emu kill without exiting. Never wait for a
# live child indefinitely, especially after a failed instrumentation run.
stop_emulator() {
  local pid=$1 signal i
  timeout -k 5 20 adb emu kill || true
  for signal in TERM KILL; do
    if ! kill -0 "$pid" 2>/dev/null; then
      wait "$pid" 2>/dev/null || true
      return 0
    fi
    kill -s "$signal" "$pid" 2>/dev/null || true
    for ((i=0; i<5; i++)); do
      sleep 1
      if ! kill -0 "$pid" 2>/dev/null; then
        wait "$pid" 2>/dev/null || true
        return 0
      fi
    done
  done
  echo 'Emulator did not exit after bounded shutdown' >&2
  return 1
}
