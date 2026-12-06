"""Check the exact launched iOS Simulator process, not just its launchd label."""
import ctypes
import os
from pathlib import Path
import plistlib
import re
import subprocess
import sys
import time

BUNDLE = 'org.kidontrack.app'


def run(*args, timeout=30, check=True):
    return subprocess.run(args, text=True, capture_output=True, timeout=timeout, check=check)


def launch_pid(output):
    match = re.fullmatch(r'org\.kidontrack\.app:\s*([1-9][0-9]*)', output.strip())
    if not match:
        raise ValueError('Simulator did not report the expected bundle and PID')
    return int(match[1])


def same_process(path, state, expected):
    return bool(path and state and not state.startswith('Z')
                and os.path.realpath(path) == os.path.realpath(expected))


def process_path(pid):
    # Simulator applications are macOS host processes. Use the actual image
    # path rather than relying on a launchd label or matching a process name.
    proc = ctypes.CDLL('/usr/lib/libproc.dylib', use_errno=True).proc_pidpath
    proc.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
    proc.restype = ctypes.c_int
    buffer = ctypes.create_string_buffer(4096)
    if proc(pid, buffer, len(buffer)) <= 0:
        return None
    return os.fsdecode(buffer.value)


def verify_process(pid, expected, device):
    path = process_path(pid)
    ps = run('ps', '-p', str(pid), '-o', 'state=', check=False)
    state = ps.stdout.strip() if ps.returncode == 0 else ''
    # Preserve the old probe as diagnostic evidence, but do not assume that
    # launchctl lists all running UIKit apps in this bootstrap namespace.
    try:
        labels = run('xcrun', 'simctl', 'spawn', device, 'launchctl', 'list', timeout=15, check=False)
        relevant = [line for line in labels.stdout.splitlines()
                    if BUNDLE in line or line.split()[:1] == [str(pid)]]
        print(f'launchctl exit={labels.returncode}; matching rows={relevant!r}', flush=True)
    except subprocess.TimeoutExpired:
        print('launchctl diagnostic timed out', flush=True)
    if not same_process(path, state, expected):
        raise RuntimeError(f'Launched PID {pid} is not the live expected executable (state={state!r}, path={path!r})')
    print(f'Live exact app PID {pid}, process state {state}', flush=True)


def diagnostics(device, pid):
    # Fresh synthetic simulator only: scope the log to this application and
    # its lifecycle; do not dump the full device or its filesystem.
    predicate = ('process == "KidOnTrack" OR ((process == "SpringBoard" OR '
                 'process == "runningboardd" OR process == "launchd") '
                 'AND eventMessage CONTAINS "org.kidontrack.app")')
    try:
        result = run('xcrun', 'simctl', 'spawn', device, 'log', 'show', '--last', '3m',
                     '--style', 'compact', '--predicate', predicate, timeout=45, check=False)
        print(f'App lifecycle log exit={result.returncode} for PID {pid}', flush=True)
        print('\n'.join(result.stdout.splitlines()[-100:])[-20000:], flush=True)
    except (OSError, subprocess.SubprocessError) as error:
        print(f'App log unavailable: {type(error).__name__}', flush=True)


def main(device, app, screenshot):
    with (app / 'Info.plist').open('rb') as stream:
        executable = plistlib.load(stream)['CFBundleExecutable']
    if executable != 'KidOnTrack':
        raise ValueError('Unexpected executable name')
    run('xcrun', 'simctl', 'install', device, str(app), timeout=180)
    container = run('xcrun', 'simctl', 'get_app_container', device, BUNDLE, 'app').stdout.strip()
    expected = Path(container) / executable
    if not expected.is_file():
        raise RuntimeError('Installed app executable missing')
    pid = None
    try:
        result = run('xcrun', 'simctl', 'launch', '--terminate-running-process', device, BUNDLE, timeout=180)
        pid = launch_pid(result.stdout)
        for delay in (3, 10):
            time.sleep(delay)
            verify_process(pid, expected, device)
        run('xcrun', 'simctl', 'io', device, 'screenshot', str(screenshot))
        if not screenshot.is_file() or screenshot.stat().st_size == 0:
            raise RuntimeError('Setup screenshot missing')
        # Check again after rendering/capture so a launch PID alone cannot pass.
        verify_process(pid, expected, device)
    except Exception:
        diagnostics(device, pid)
        try:
            run('xcrun', 'simctl', 'io', device, 'screenshot', str(screenshot), check=False)
        except (OSError, subprocess.SubprocessError):
            pass
        raise


if __name__ == '__main__':
    main(sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]))
