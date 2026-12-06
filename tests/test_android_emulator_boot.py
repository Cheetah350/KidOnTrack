"""Exercise the CI shell helpers with fake SDK tools, not an actual Android device."""
import os
from pathlib import Path
import shutil
import subprocess

import pytest

HELPER = Path(__file__).with_name('android_emulator_boot.sh').resolve()
pytestmark = pytest.mark.skipif(os.name != 'posix' or not shutil.which('bash'), reason='Requires Bash on POSIX')


def shell(tmp_path, body, **env):
    return subprocess.run(['bash', '-euo', 'pipefail', '-c', 'source "$1"\n' + body, 'test', str(HELPER)],
                          env={**os.environ, 'RUNNER_TEMP': str(tmp_path), **env},
                          text=True, capture_output=True, timeout=10)


AVD = r'''
avdmanager() {
    read -r answer; [[ "$answer" == no ]] || return 10
    [[ "$ANDROID_USER_HOME" == "$ANDROID_EMULATOR_HOME" ]] || return 11
    [[ "$ANDROID_AVD_HOME" == "$ANDROID_USER_HOME/avd" ]] || return 12
    [[ ! -v ANDROID_SDK_HOME ]] || return 13
    [[ "$*" == *"--path $ANDROID_AVD_HOME/kot-qualification.avd" ]] || return 14
    mkdir -p "$ANDROID_AVD_HOME/kot-qualification.avd"
    printf 'path=%s\n' "$ANDROID_AVD_HOME/kot-qualification.avd" > "$ANDROID_AVD_HOME/kot-qualification.ini"
    printf 'image.sysdir.1=fixture\n' > "$ANDROID_AVD_HOME/kot-qualification.avd/config.ini"
    case "$FAULT" in
        missing) rm "$ANDROID_AVD_HOME/kot-qualification.ini";;
        missing-config) rm "$ANDROID_AVD_HOME/kot-qualification.avd/config.ini";;
        wrong-path) printf 'path=/wrong\n' > "$ANDROID_AVD_HOME/kot-qualification.ini";;
        create-error) return 7;;
    esac
}
fixture_emulator() {
    [[ "$1" == -list-avds ]] || return 20
    [[ "$ANDROID_AVD_HOME" == "$ANDROID_USER_HOME/avd" ]] || return 21
    if [[ "$FAULT" == list-error ]]; then return 22; fi
    if [[ "$FAULT" == hidden ]]; then printf 'kot-qualification-other\n'; else printf 'kot-qualification\n'; fi
}
prepare_avd kot-qualification fixture_emulator
'''


def test_shared_avd_registry_overrides_conflicting_environment(tmp_path):
    result = shell(tmp_path, AVD, FAULT='', ANDROID_AVD_HOME='/wrong/avd',
                   ANDROID_USER_HOME='/wrong/user', ANDROID_EMULATOR_HOME='/wrong/emulator', ANDROID_SDK_HOME='/wrong/legacy')
    assert result.returncode == 0, result.stderr
    assert 'AVDs visible to emulator:\nkot-qualification' in result.stdout
    assert len(list(tmp_path.glob('kot-android.*/.android/avd/kot-qualification.ini'))) == 1


@pytest.mark.parametrize('fault', ['missing', 'missing-config', 'wrong-path', 'hidden', 'create-error', 'list-error'])
def test_refuse_unusable_avd(tmp_path, fault):
    result = shell(tmp_path, AVD, FAULT=fault)
    assert result.returncode != 0, result.stdout


@pytest.mark.parametrize('output', ['1', '1\r'])
def test_live_boot_completed(tmp_path, output):
    result = shell(tmp_path, r'''
kill() { return 0; }
timeout() { printf '%s\n' "$BOOT_OUTPUT"; }
wait_for_emulator_boot 123 5
''', BOOT_OUTPUT=output)
    assert result.returncode == 0, result.stderr
    assert 'Android boot completed' in result.stdout


def test_process_dead_before_adb(tmp_path):
    result = shell(tmp_path, r'''
kill() { return 1; }
timeout() { echo 'unexpected ADB call' >&2; return 5; }
wait_for_emulator_boot 123 5
''')
    assert result.returncode != 0
    assert 'Emulator exited before Android boot completed' in result.stderr
    assert 'unexpected ADB call' not in result.stderr


def test_process_dies_during_boot_check(tmp_path):
    result = shell(tmp_path, r'''
checks=0
kill() { checks=$((checks+1)); (( checks == 1 )); }
timeout() { printf '1\n'; }
wait_for_emulator_boot 123 5
''')
    assert result.returncode != 0
    assert 'Emulator exited during boot check' in result.stderr


def test_pending_boot_timeout(tmp_path):
    result = shell(tmp_path, r'''
kill() { return 0; }
timeout() { return 124; }
sleep() { SECONDS=100; }
wait_for_emulator_boot 123 2
''')
    assert result.returncode != 0
    assert 'Android did not boot within 2s' in result.stderr


@pytest.mark.parametrize('fault,expected_signals,expected_rc', [
    ('already-exited', '', 0), ('term', 'TERM', 0), ('kill', 'TERM KILL', 0),
    ('stubborn', 'TERM KILL', 1),
])
def test_bounded_emulator_cleanup(tmp_path, fault, expected_signals, expected_rc):
    result = shell(tmp_path, r'''
state=live
signals=''
if [[ "$FAULT" == already-exited ]]; then state=dead; fi
timeout() { [[ "$*" == '-k 5 20 adb emu kill' ]] || return 9; echo adb-stop; return 124; }
kill() {
    if [[ "$1" == -0 ]]; then [[ "$state" == live ]]; return; fi
    [[ "$1" == -s && "$3" == 123 ]] || return 9
    signals="${signals:+$signals }$2"
    if [[ "$FAULT" == term && "$2" == TERM || "$FAULT" == kill && "$2" == KILL ]]; then state=dead; fi
    return 0
}
sleep() { :; }
wait() { [[ "$state" == dead && "$1" == 123 ]] || { echo unsafe-wait; return 9; }; echo reaped; }
rc=0
stop_emulator 123 || rc=$?
printf 'signals=%s\n' "$signals"
exit "$rc"
''', FAULT=fault)
    assert result.returncode == expected_rc, result.stderr
    assert 'adb-stop' in result.stdout
    assert f'signals={expected_signals}\n' in result.stdout
    assert 'unsafe-wait' not in result.stdout
    assert ('reaped' in result.stdout) == (expected_rc == 0)


def test_acceptance_requests_machine_readable_instrumentation():
    script = HELPER.with_name('android_emulator_acceptance.sh').read_text()
    assert 'adb shell am instrument -w -r ' in script
    assert 'check_android_instrumentation.py' in script
