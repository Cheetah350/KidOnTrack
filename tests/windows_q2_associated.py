"""Disposable Windows hosted CI only: actual published ClientWindow + WebView2.

The fixture imports only its own ephemeral constrained public CA into the
runner's CurrentUser Root store and removes exactly that certificate afterwards.
"""
from contextlib import contextmanager
import csv
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

from q2_desktop_fixture import Family


def require_runner(env, platform):
    if (platform != 'win32' or env.get('GITHUB_ACTIONS') != 'true' or
            env.get('RUNNER_ENVIRONMENT') != 'github-hosted' or env.get('RUNNER_OS') != 'Windows' or
            not env.get('RUNNER_TEMP') or not env.get('LOCALAPPDATA') or not env.get('SystemRoot')):
        raise RuntimeError('Disposable hosted Windows runner required')


def tool(name, *args, timeout=30, check=True):
    path = Path(os.environ['SystemRoot']) / 'System32' / (name + '.exe')
    return subprocess.run([str(path), *args], text=True, capture_output=True, timeout=timeout, check=check)


@contextmanager
def trusted_issuer(identity):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    cert = x509.load_der_x509_certificate(Path(identity['trust']).read_bytes())
    if cert.fingerprint(hashes.SHA256()).hex() != identity['sha256']:
        raise RuntimeError('Fixture issuer fingerprint mismatch')
    thumbprint = cert.fingerprint(hashes.SHA1()).hex()
    if tool('certutil', '-user', '-store', 'Root', thumbprint, check=False).returncode == 0:
        raise RuntimeError('Fixture CA unexpectedly present before test')
    try:
        tool('certutil', '-user', '-f', '-addstore', 'Root', identity['trust'])
        tool('certutil', '-user', '-store', 'Root', thumbprint)
        yield cert
    finally:
        # Never clear a store or remove any other certificate.
        if tool('certutil', '-user', '-store', 'Root', thumbprint, check=False).returncode == 0:
            tool('certutil', '-user', '-delstore', 'Root', thumbprint)
        if tool('certutil', '-user', '-store', 'Root', thumbprint, check=False).returncode == 0:
            raise RuntimeError('Fixture CA cleanup failed')


def phase(harness, fixture, name):
    process = subprocess.Popen(['dotnet', str(harness), str(fixture), name], text=True,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        out, err = process.communicate(timeout=150)
    except subprocess.TimeoutExpired:
        tool('taskkill', '/PID', str(process.pid), '/T', '/F', check=False)
        if process.poll() is None:
            process.kill()
        process.communicate(timeout=15)
        raise RuntimeError('Windows native test process timed out') from None
    if process.returncode != 0:
        print(err[:2000], flush=True)
        raise RuntimeError('Windows native phase failed: ' + name)
    match = re.fullmatch(r'Windows associated phase passed: ' + re.escape(name) + r'; browser=([1-9][0-9]*)\s*', out)
    if not match:
        raise RuntimeError('Missing exact native phase receipt')
    pid = match[1]
    deadline = time.monotonic() + 30
    while True:
        result = tool('tasklist', '/FI', 'PID eq ' + pid, '/FO', 'CSV', '/NH')
        present = any(len(row) >= 2 and row[1] == pid for row in csv.reader(result.stdout.splitlines()))
        if not present:
            break
        if time.monotonic() >= deadline:
            raise RuntimeError('WebView2 browser process did not exit')
        time.sleep(0.5)
    print('Windows associated phase:', name, 'passed; application and WebView2 browser exited', flush=True)


def run(harness):
    require_runner(os.environ, sys.platform)
    harness = Path(harness).resolve(strict=True)
    if not harness.is_relative_to(Path(os.environ['RUNNER_TEMP']).resolve()):
        raise RuntimeError('Harness outside runner temp')
    profile = Path(os.environ['LOCALAPPDATA']).resolve(strict=True) / 'KidOnTrack' / 'Client'
    if profile.parent.exists() or profile.parent.is_symlink():
        raise RuntimeError('Refusing to touch an existing client profile')
    with tempfile.TemporaryDirectory(prefix='kot-windows-q2-', dir=os.environ['RUNNER_TEMP']) as scratch:
        root = Path(scratch).resolve()
        family = Family(root)
        try:
            with trusted_issuer(family.identity):
                fixture = root / 'fixture.json'
                with family.online():
                    fixture.write_text(json.dumps({**family.prepare(), 'profile': str(profile)}), encoding='utf-8')
                    phase(harness, fixture, 'associate')
                    device = family.associated_device()
                    family.completed()
                phase(harness, fixture, 'offline')
                family.completed()
                phase(harness, fixture, 'persist')
                family.completed()
                op = json.loads((root / 'operation.json').read_text(encoding='utf-8'))
                assert re.fullmatch(r'[A-Za-z0-9_-]{16,128}', op)
                with family.online():
                    phase(harness, fixture, 'reconnect')
                    family.completed(True, op)
                    family.revoke(device)
                    phase(harness, fixture, 'revoked')
                    family.completed(True, op)
                phase(harness, fixture, 'revokedOffline')
        finally:
            if profile.exists():
                shutil.rmtree(profile)
            if profile.parent.is_dir():
                profile.parent.rmdir()
    print('Windows associated lifecycle: six phases passed, exact receipt and no duplicate completion', flush=True)


if __name__ == '__main__':
    run(sys.argv[1])
