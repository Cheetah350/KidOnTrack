"""Real legacy Debug client -> signed Release WebView2 migration on hosted Windows."""
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile

from q2_desktop_fixture import Family
from windows_q2_associated import phase, require_runner, trusted_issuer


def run(signed, legacy):
    require_runner(os.environ, sys.platform)
    temp = Path(os.environ['RUNNER_TEMP']).resolve(strict=True)
    signed, legacy = (Path(p).resolve(strict=True) for p in (signed, legacy))
    if signed == legacy or any(not p.is_relative_to(temp) for p in (signed, legacy)):
        raise RuntimeError('Distinct hosted test harnesses required')
    profile = Path(os.environ['LOCALAPPDATA']).resolve(strict=True) / 'KidOnTrack' / 'Client'
    if profile.parent.exists() or profile.parent.is_symlink():
        raise RuntimeError('Refusing to touch an existing client profile')
    with tempfile.TemporaryDirectory(prefix='kot-windows-migration-', dir=temp) as scratch:
        root = Path(scratch).resolve()
        family = Family(root)
        fixture = root / 'fixture.json'
        try:
            with trusted_issuer(family.identity):
                exercise(family, fixture, profile, signed, legacy)
        finally:
            if profile.is_dir():
                shutil.rmtree(profile)
            if profile.parent.is_dir():
                profile.parent.rmdir()


def exercise(family, fixture, profile, signed, legacy):
    root = fixture.parent
    with family.online():
        fixture.write_text(json.dumps({**family.prepare(), 'profile': str(profile)}), encoding='utf-8')
        phase(legacy, fixture, 'legacyAssociate')
        device = family.associated_device()
    phase(legacy, fixture, 'legacyOffline')
    family.completed()
    op = json.loads((root / 'operation.json').read_text(encoding='utf-8'))
    assert re.fullmatch(r'[A-Za-z0-9_-]{16,128}', op)
    # No marker manipulation, data injection or server during the
    # transition. The signed client's actual startup must migrate.
    assert not (profile / 'native-shell-v1').exists()
    phase(signed, fixture, 'migrate')
    family.completed()
    assert (profile / 'native-shell-v1').read_bytes() == b'\x01'
    phase(signed, fixture, 'persist')
    family.completed()
    with family.online():
        phase(signed, fixture, 'reconnect')
        assert family.associated_device() == device
        family.completed(True, op)
    print('Windows legacy migration: selective executable cleanup, same profile and queued ID, cold-start and exact server replay passed', flush=True)


if __name__ == '__main__':
    run(*sys.argv[1:])
