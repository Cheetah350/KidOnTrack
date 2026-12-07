"""Disposable Windows hosted CI only: actual published ClientWindow + WebView2.

The fixture imports only its own ephemeral constrained public CA into the
runner's LocalMachine Root store (noninteractive hosted administration)
and removes exactly that certificate afterwards.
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
from q2_desktop_recovery import Recovery, checked
from q2_parent_fixture import administrative_state, acknowledged, parent_invite, parent_online, switch_invite


def require_runner(env, platform):
    if (platform != 'win32' or env.get('GITHUB_ACTIONS') != 'true' or
            env.get('RUNNER_ENVIRONMENT') != 'github-hosted' or env.get('RUNNER_OS') != 'Windows' or
            not env.get('RUNNER_TEMP') or not env.get('LOCALAPPDATA') or not env.get('SystemRoot')):
        raise RuntimeError('Disposable hosted Windows runner required')


def tool(name, *args, timeout=30, check=True):
    path = Path(os.environ['SystemRoot']) / 'System32' / (name + '.exe')
    return subprocess.run([str(path), *args], text=True, capture_output=True, timeout=timeout, check=check)


def root_store(action, identity):
    require_runner(os.environ, sys.platform)
    if action not in ('probe', 'add', 'remove'):
        raise ValueError('Invalid synthetic trust operation')
    path = Path(identity['trust']).resolve(strict=True)
    if not path.is_relative_to(Path(os.environ['RUNNER_TEMP']).resolve(strict=True)):
        raise RuntimeError('Fixture CA outside runner temp')
    powershell = Path(os.environ['SystemRoot']) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
    script = Path(__file__).with_name('windows_q2_root.ps1').resolve(strict=True)
    result = subprocess.run([str(powershell), '-NoProfile', '-NonInteractive', '-File', str(script),
                             '-Operation', action, '-CertificatePath', str(path),
                             '-ExpectedSha256', identity['sha256']], text=True, capture_output=True,
                            check=True, timeout=90)
    receipt = result.stdout.strip()
    if receipt not in ('present', 'absent'):
        raise RuntimeError('Missing exact fixture root store receipt')
    if (action == 'add' and receipt != 'present') or (action == 'remove' and receipt != 'absent'):
        raise RuntimeError('Fixture root store operation not confirmed')
    return receipt == 'present'


@contextmanager
def trusted_issuer(identity):
    import ipaddress
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    cert = x509.load_der_x509_certificate(Path(identity['trust']).read_bytes())
    if cert.fingerprint(hashes.SHA256()).hex() != identity['sha256']:
        raise RuntimeError('Fixture issuer fingerprint mismatch')
    basic = cert.extensions.get_extension_for_class(x509.BasicConstraints)
    names = cert.extensions.get_extension_for_class(x509.NameConstraints)
    if (cert.subject != cert.issuer or not basic.critical or not basic.value.ca or basic.value.path_length != 0
            or not names.critical or names.value.excluded_subtrees is not None
            or names.value.permitted_subtrees != [x509.IPAddress(ipaddress.ip_network('127.0.0.1/32'))]):
        raise RuntimeError('Fixture issuer must be constrained to loopback')
    if root_store('probe', identity):
        raise RuntimeError('Fixture CA unexpectedly present before test')
    try:
        if not root_store('add', identity) or not root_store('probe', identity):
            raise RuntimeError('Fixture CA installation not confirmed')
        print('Windows fixture CA installed and verified by SHA256', flush=True)
        yield cert
    finally:
        # Also clean up after an ambiguous timeout during installation. Only
        # the exact, previously absent fixture may be removed.
        if root_store('remove', identity) or root_store('probe', identity):
            raise RuntimeError('Fixture CA cleanup failed')
        print('Windows fixture CA removed and absence verified', flush=True)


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
    parked = profile.parent / 'Client-q2-child'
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
                recovery = Recovery(profile, profile / 'VerifiedShell', harness.parent / 'kot-shell',
                                    lambda: checked(profile / 'native-shell-v1', profile).read_bytes())
                for fault in ('recoverMarker', 'recoverCorrupt', 'recoverEvicted'):
                    family.offline()
                    recovery.transition(fault)
                    phase(harness, fixture, 'persist')
                    family.completed()
                    print('Windows associated shell recovery:', fault, 'passed', flush=True)
                recovery.transition('verifyRecovery')
                op = json.loads((root / 'operation.json').read_text(encoding='utf-8'))
                assert re.fullmatch(r'[A-Za-z0-9_-]{16,128}', op)
                with family.online():
                    phase(harness, fixture, 'reconnect')
                    family.completed(True, op)
                phase(harness, fixture, 'pendingUndo')
                phase(harness, fixture, 'persistUndo')
                family.completed(True, op)
                with family.online():
                    family.revoke(device)
                    phase(harness, fixture, 'revoked')
                    family.completed(True, op)
                phase(harness, fixture, 'revokedOffline')
                family.completed(True, op)
                # Preserve the revoked synthetic child profile, rather than
                # erase pending intentions to make the new scenario pass.
                if parked.exists() or parked.is_symlink():
                    raise RuntimeError('Unexpected parked test profile')
                profile.rename(parked)
                unexpected = []
                baseline = administrative_state(family)
                with parent_online(family, unexpected):
                    parent = parent_invite(family)
                    fixture.write_text(json.dumps({**parent, 'profile': str(profile)}), encoding='utf-8')
                    phase(harness, fixture, 'parentAssociate')
                    parent_device = acknowledged(family, parent['uid'])
                phase(harness, fixture, 'parentOffline')
                phase(harness, fixture, 'parentPersist')
                with parent_online(family, unexpected):
                    phase(harness, fixture, 'parentReconnect')
                    switch = switch_invite(family)
                    fixture.write_text(json.dumps({**parent, **switch, 'profile': str(profile)}), encoding='utf-8')
                    phase(harness, fixture, 'parentSwitch')
                    assert not any(d['device_id'] == parent_device for d in family.api('GET', '/api/devices'))
                    acknowledged(family, switch['switch_uid'])
                phase(harness, fixture, 'switchedOffline')
                assert administrative_state(family) == baseline and not unexpected
                family.completed(True, op)
                assert parked.is_dir()
                print('Windows parent lifecycle: six phases passed, read-only cold start, no administrative draft or replay, explicit logout and isolated child switch', flush=True)
        finally:
            if profile.exists():
                shutil.rmtree(profile)
            if parked.is_dir():
                shutil.rmtree(parked)
            if profile.parent.is_dir():
                profile.parent.rmdir()
    print('Windows associated lifecycle: eleven phases passed, three shell recoveries, pending undo revoked, exact receipt and no duplicate completion', flush=True)


if __name__ == '__main__':
    run(sys.argv[1])
