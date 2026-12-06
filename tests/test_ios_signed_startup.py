"""Test the host oracle with synthetic package trees, without claiming iOS runtime."""
import shutil

import pytest

import ios_signed_startup as setup

BUNDLE = 'a' * 64
PROFILE = '12345678-1234-1234-1234-123456789abc'
GENERATION = BUNDLE + '-' + PROFILE


@pytest.fixture
def fixture(tmp_path):
    source = tmp_path / 'bundle'
    (source / 'assets').mkdir(parents=True)
    for name in ('manifest.kot', 'worker.js', 'assets/fixture'):
        (source / name).write_bytes(name.encode())
    root = tmp_path / 'NativeShell'
    store = root / 'generations'
    store.mkdir(parents=True)
    shutil.copytree(source, store / GENERATION)
    (root / 'profile-v1').write_text(PROFILE)
    (store / 'active').write_text(GENERATION + '\n')
    return root, store / GENERATION, setup.inventory(source)


def test_exact_state(fixture):
    root, _, expected = fixture
    assert setup.state(root, BUNDLE, expected) == (PROFILE, GENERATION)


@pytest.mark.parametrize('fault', ['missing-marker', 'wrong-bundle', 'bad-profile', 'crlf-marker', 'pending', 'corruption', 'extra-file', 'missing-asset'])
def test_reject_incomplete_or_wrong_state(fixture, fault):
    root, generation, expected = fixture
    if fault == 'missing-marker':
        (root / 'generations/active').unlink()
    elif fault == 'wrong-bundle':
        (root / 'generations/active').write_text('b' * 64 + '-' + PROFILE + '\n')
    elif fault == 'bad-profile':
        (root / 'profile-v1').write_text('invalid')
    elif fault == 'crlf-marker':
        (root / 'generations/active').write_bytes((GENERATION + '\r\n').encode())
    elif fault == 'pending':
        (root / 'profile-migration-v1').touch()
    elif fault == 'corruption':
        (generation / 'worker.js').write_bytes(b'wrong')
    elif fault == 'extra-file':
        (generation / 'assets/extra').touch()
    else:
        (generation / 'assets/fixture').unlink()
    with pytest.raises(ValueError):
        setup.state(root, BUNDLE, expected)


def test_await_state_fails_closed(fixture):
    root, generation, expected = fixture
    (generation / 'worker.js').write_bytes(b'wrong')
    with pytest.raises(RuntimeError, match='did not publish verified state'):
        setup.await_state(root, BUNDLE, expected, timeout=0)


def test_reject_symlink(fixture):
    root, generation, expected = fixture
    worker = generation / 'worker.js'
    worker.unlink()
    try:
        worker.symlink_to(generation / 'manifest.kot')
    except (OSError, NotImplementedError):
        pytest.skip('Symlinks not available')
    with pytest.raises(ValueError):
        setup.state(root, BUNDLE, expected)


def test_exit_gate(monkeypatch):
    monkeypatch.setattr(setup.smoke, 'process_path', lambda pid: None)
    setup.wait_for_exit(123, timeout=0)
    monkeypatch.setattr(setup.smoke, 'process_path', lambda pid: '/still-running')
    with pytest.raises(RuntimeError, match='did not terminate'):
        setup.wait_for_exit(123, timeout=0)
