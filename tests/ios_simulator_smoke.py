"""Check the exact launched iOS Simulator process, not just its launchd label."""
import ctypes
import json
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


def installed_container(device, kind):
    """Retry only a timed-out, read-only simctl query, with a fixed budget."""
    if kind not in ('app', 'data'):
        raise ValueError('Unexpected simulator container kind')
    for attempt in range(2):
        try:
            value = run('xcrun', 'simctl', 'get_app_container', device, BUNDLE, kind, timeout=60).stdout.strip()
        except subprocess.TimeoutExpired:
            if attempt == 1:
                raise
            print(f'Simulator {kind} container query timed out; retrying once', flush=True)
            time.sleep(2)
            continue
        path = Path(value)
        if not path.is_absolute() or not path.is_dir():
            raise RuntimeError('Invalid installed simulator container')
        return path.resolve(strict=True)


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


def crash_summary(text, pid):
    """Extract only termination data from the two-object Apple IPS format."""
    if pid is None:
        return None
    try:
        decoder = json.JSONDecoder()
        text = text.lstrip()
        header, end = decoder.raw_decode(text)
        body, _ = decoder.raw_decode(text[end:].lstrip())
        if not isinstance(header, dict) or not isinstance(body, dict):
            return None
        bundle = body.get('bundleInfo', {}).get('CFBundleIdentifier')
        if bundle != BUNDLE or header.get('bundleID', BUNDLE) != BUNDLE or body.get('pid') != pid:
            return None
        return {key: body[key] for key in ('termination', 'exception', 'asi') if key in body}
    except (ValueError, TypeError, AttributeError):
        return None


def report_crash(roots, pid, launched_at):
    for root in roots:
        try:
            candidates = []
            for path in root.glob('KidOnTrack*.ips'):
                if path.is_file() and not path.is_symlink():
                    stat = path.stat()
                    if stat.st_mtime >= launched_at and stat.st_size <= 2_000_000:
                        candidates.append((stat.st_mtime, path))
            for _, path in sorted(candidates, reverse=True)[:8]:
                with path.open('rb') as stream:
                    raw = stream.read(2_000_001)
                if len(raw) > 2_000_000:
                    continue
                summary = crash_summary(raw.decode('utf-8', errors='replace'), pid)
                if summary is not None:
                    print('App crash report: ' + json.dumps(summary, ensure_ascii=False)[:8000], flush=True)
                    return True
        except OSError:
            continue
    print('No matching app IPS report available', flush=True)
    return False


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
        lines = result.stdout.splitlines()
        loader = [line for line in lines if re.search(r'dyld|library not loaded|symbol not found|reason: tried', line, re.I)]
        print('Loader diagnostics:\n' + '\n'.join(loader[-50:])[-12000:], flush=True)
        print('\n'.join(lines[-60:])[-12000:], flush=True)
    except (OSError, subprocess.SubprocessError) as error:
        print(f'App log unavailable: {type(error).__name__}', flush=True)


def main(device, app, screenshot, *, install=True):
    with (app / 'Info.plist').open('rb') as stream:
        executable = plistlib.load(stream)['CFBundleExecutable']
    if executable != 'KidOnTrack':
        raise ValueError('Unexpected executable name')
    if install:
        run('xcrun', 'simctl', 'install', device, str(app), timeout=180)
    expected = installed_container(device, 'app') / executable
    if not expected.is_file():
        raise RuntimeError('Installed app executable missing')
    pid = None
    launched_at = time.time()
    stderr = screenshot.with_suffix('.stderr.log').resolve()
    try:
        result = run('xcrun', 'simctl', 'launch', '--terminate-running-process',
                     f'--stderr={stderr}', device, BUNDLE, timeout=180)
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
            with stderr.open('rb') as stream:
                stream.seek(max(0, stderr.stat().st_size - 12000))
                print('App stderr:\n' + stream.read(12000).decode('utf-8', errors='replace'), flush=True)
        except OSError:
            print('App stderr unavailable', flush=True)
        roots = [Path.home() / 'Library/Logs/DiagnosticReports',
                 Path.home() / 'Library/Developer/CoreSimulator/Devices' / device / 'data/Library/Logs/CrashReporter']
        report_crash(roots, pid, launched_at)
        try:
            run('xcrun', 'simctl', 'io', device, 'screenshot', str(screenshot), check=False)
        except (OSError, subprocess.SubprocessError):
            pass
        raise
    return pid


if __name__ == '__main__':
    main(sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]))
