"""Exercise signed setup and generation recovery in a disposable iOS simulator.

No family server, user account, or production key is involved. A fresh setup
profile is not evidence of an associated child's offline cold start.
"""
import argparse
import hashlib
from pathlib import Path
import plistlib
import re
import time

import ios_simulator_smoke as smoke

UUID = r'[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}'
CORRUPT = b'corrupt-synthetic-worker\n'


def marker(path, pattern):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 128:
        raise ValueError('Missing or invalid marker')
    value = path.read_bytes().decode('ascii')
    if not re.fullmatch(pattern, value):
        raise ValueError('Invalid marker identity')
    return value


def inventory(root):
    if root.is_symlink() or not root.is_dir():
        raise ValueError('Invalid package directory')
    if {p.name for p in root.iterdir()} != {'manifest.kot', 'worker.js', 'assets'}:
        raise ValueError('Unexpected package entries')
    assets = root / 'assets'
    if assets.is_symlink() or not assets.is_dir():
        raise ValueError('Invalid assets directory')
    entries = [root / 'manifest.kot', root / 'worker.js', *assets.iterdir()]
    if not 3 <= len(entries) <= 258:
        raise ValueError('Invalid asset count')
    result = {}
    total = 0
    for path in entries:
        if path.is_symlink() or not path.is_file():
            raise ValueError('Unexpected package file type')
        size = path.stat().st_size
        total += size
        if total > 64 * 1024 * 1024:
            raise ValueError('Unexpected package size')
        result[path.relative_to(root).as_posix()] = (size, hashlib.sha256(path.read_bytes()).hexdigest())
    return result


def state(root, bundle, expected):
    if root.is_symlink() or not root.is_dir():
        raise ValueError('Invalid native shell root')
    profile = marker(root / 'profile-v1', UUID)
    if (root / 'profile-migration-v1').exists():
        raise ValueError('Unexpected pending migration in fresh fixture')
    generations = root / 'generations'
    if generations.is_symlink() or not generations.is_dir():
        raise ValueError('Invalid generations directory')
    name = marker(generations / 'active', re.escape(bundle) + '-' + UUID + '\n').rstrip('\n')
    if inventory(generations / name) != expected:
        raise ValueError('Selected generation differs from authorized bundled bytes')
    return profile, name


def await_state(root, bundle, expected, timeout=30):
    deadline = time.monotonic() + timeout
    while True:
        try:
            return state(root, bundle, expected)
        except (OSError, ValueError) as error:
            if time.monotonic() >= deadline:
                raise RuntimeError('Signed runtime did not publish verified state') from error
            time.sleep(0.5)


def wait_for_exit(pid, timeout=15):
    deadline = time.monotonic() + timeout
    while smoke.process_path(pid) is not None:
        if time.monotonic() >= deadline:
            raise RuntimeError('Simulator process did not terminate')
        time.sleep(0.25)


def main(device, app, output):
    # Only a simulator in GitHub CI, and only the just-built signed fixture.
    import os
    if os.environ.get('GITHUB_ACTIONS') != 'true' or not re.fullmatch(UUID, device.lower()):
        raise RuntimeError('Disposable hosted simulator required')
    with (app / 'Info.plist').open('rb') as stream:
        info = plistlib.load(stream)
    bundle = info['KotShellBundle']
    if info['CFBundleIdentifier'] != smoke.BUNDLE or not re.fullmatch('[a-f0-9]{64}', bundle):
        raise ValueError('Signed fixture required')
    expected = inventory(app / 'kot-shell')
    output.mkdir(parents=True, exist_ok=True)
    smoke.run('xcrun', 'simctl', 'uninstall', device, smoke.BUNDLE, timeout=60)
    pid = smoke.main(device, app, output / 'signed-setup.png')
    data = Path(smoke.run('xcrun', 'simctl', 'get_app_container', device, smoke.BUNDLE, 'data').stdout.strip()).resolve(strict=True)
    device_root = (Path.home() / 'Library/Developer/CoreSimulator/Devices' / device / 'data').resolve(strict=True)
    if not data.is_relative_to(device_root) or data == device_root:
        raise ValueError('Unexpected simulator data path')
    root = data / 'Library/Application Support/NativeShell'
    profile, generation = await_state(root, bundle, expected)
    generations = root / 'generations'
    print('Signed iOS setup selected verified bundled bytes and committed a fresh profile', flush=True)

    def stop():
        smoke.run('xcrun', 'simctl', 'terminate', device, smoke.BUNDLE, timeout=60)
        wait_for_exit(pid)

    def restart(label):
        nonlocal pid
        pid = smoke.main(device, app, output / (label + '.png'), install=False)
        return await_state(root, bundle, expected)

    stop()
    (generations / 'active').unlink()
    assert restart('marker-recovery') == (profile, generation), 'Lost marker must select the surviving exact generation'
    print('Signed iOS marker recovery retained the same generation and profile', flush=True)

    stop()
    worker = generations / generation / 'worker.js'
    worker.write_bytes(CORRUPT)
    repaired_profile, repaired_generation = restart('corruption-recovery')
    assert repaired_profile == profile and repaired_generation != generation
    assert worker.read_bytes() == CORRUPT, 'Damaged generation must not be modified or removed by repair'
    print('Signed iOS corruption recovery installed exact new generation and retained profile', flush=True)
    stop()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('device')
    parser.add_argument('app', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    main(args.device, args.app, args.output)
