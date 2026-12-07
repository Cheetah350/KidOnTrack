"""Portable fault orchestration only; native loaders run on hosted CI."""
import shutil
import pytest
from q2_desktop_recovery import Recovery, CORRUPT, checked

BUNDLE = 'a' * 64
NAMES = [BUNDLE + '-00000000-0000-0000-0000-00000000000' + str(i) for i in range(3)]


@pytest.fixture
def setup(tmp_path):
    package = tmp_path / 'package'
    (package / 'assets').mkdir(parents=True)
    (package / 'manifest.kot').write_text('KOT-SHELL-PACKAGE-1\n' + BUNDLE + '\n')
    (package / 'worker.js').write_bytes(b'original')
    (package / 'assets/a').write_bytes(b'asset')
    profile = tmp_path / 'profile'
    store = profile / 'store'
    store.mkdir(parents=True)
    identity = profile / 'identity'
    identity.write_bytes(b'1')
    data = profile / 'user-data'
    data.write_bytes(b'synthetic queue untouched')
    def select(index):
        store.mkdir(exist_ok=True)
        if not (store / NAMES[index]).exists():
            shutil.copytree(package, store / NAMES[index])
        (store / 'active').write_bytes((NAMES[index] + '\n').encode())
    select(0)
    return Recovery(profile, store, package, identity.read_bytes), select, identity, data


def test_exact_recovery_and_data_untouched(setup):
    r, select, identity, data = setup
    r.transition('recoverMarker')
    assert not (r.store / 'active').exists()
    select(0)
    r.transition('recoverCorrupt')
    assert (r.store / NAMES[0] / 'worker.js').read_bytes() == CORRUPT
    select(1)
    r.transition('recoverEvicted')
    assert not r.store.exists() and r.parked.is_dir()
    select(2)
    r.transition('verifyRecovery')
    assert r.stage == 4 and data.read_bytes() == b'synthetic queue untouched'
    assert identity.read_bytes() == b'1'
    with pytest.raises(ValueError, match='transition'):
        r.transition('verifyRecovery')


@pytest.mark.parametrize('fault', ['marker-new', 'corrupt-same', 'evicted-old', 'profile', 'asset', 'parked', 'out-of-order'])
def test_recovery_fails_closed(setup, fault):
    r, select, identity, _ = setup
    if fault == 'out-of-order':
        with pytest.raises(ValueError, match='transition'):
            r.transition('recoverCorrupt')
        return
    r.transition('recoverMarker')
    select(1 if fault == 'marker-new' else 0)
    if fault == 'profile':
        identity.write_bytes(b'2')
    if fault == 'asset':
        (r.store / NAMES[0] / 'assets/a').write_bytes(b'damaged')
    if fault in ('profile', 'asset', 'marker-new'):
        with pytest.raises(ValueError):
            r.transition('recoverCorrupt')
        return
    r.transition('recoverCorrupt')
    select(0 if fault == 'corrupt-same' else 1)
    if fault == 'corrupt-same':
        with pytest.raises(ValueError):
            r.transition('recoverEvicted')
        return
    r.transition('recoverEvicted')
    select(1 if fault == 'evicted-old' else 2)
    if fault == 'parked':
        (r.parked / NAMES[1] / 'worker.js').write_bytes(b'changed')
    with pytest.raises(ValueError):
        r.transition('verifyRecovery')


def test_rejects_redirected_generation(setup, tmp_path):
    r, _, _, _ = setup
    path = r.store / NAMES[0]
    path.rename(tmp_path / 'outside')
    path.symlink_to(tmp_path / 'outside', target_is_directory=True)
    with pytest.raises(ValueError, match='Redirected'):
        r.transition('recoverMarker')


def test_rejects_lexical_traversal(setup):
    r, _, _, _ = setup
    with pytest.raises(ValueError, match='traversal'):
        checked(r.boundary / '..' / 'outside', r.boundary)
