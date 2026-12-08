"""Exercise the real signed-state and fixture continuity checks on disk."""
import shutil
from pathlib import Path

import pytest

from ios_parent_identity import ParentProfileContinuity, require_same_parent_profile
import ios_signed_startup as signed


@pytest.fixture
def associated(tmp_path):
    data = tmp_path.resolve() / 'original'
    root = data / 'Library/Application Support/NativeShell'
    bundle = 'a' * 64
    profile = '12345678-1234-1234-1234-123456789abc'
    generation = bundle + '-' + profile
    directory = root / 'generations' / generation
    (directory / 'assets').mkdir(parents=True)
    (directory / 'manifest.kot').write_bytes(b'synthetic manifest')
    (directory / 'worker.js').write_bytes(b'synthetic worker')
    (directory / 'assets/app.js').write_bytes(b'synthetic app')
    (root / 'profile-v1').write_text(profile, encoding='ascii')
    (directory.parent / 'active').write_text(generation + '\n', encoding='ascii')
    return data, root, generation, ParentProfileContinuity(bundle, signed.inventory(directory))


@pytest.mark.parametrize('move', ['rename', 'copy'])
def test_continuity_after_container_relocation(associated, move, capsys):
    data, root, generation, check = associated
    before = check.read(data)
    moved = data.with_name('relocated')
    if move == 'rename':
        data.rename(moved)
    else:
        shutil.copytree(data, moved)
        shutil.rmtree(data)
    after = check.read(moved)
    require_same_parent_profile(before, after)
    assert before[1:] == after[1:]
    assert capsys.readouterr().out.strip() == 'Q2 parent identity: containerSame=0 profileSame=1 generationSame=1 witnessVerified=1'


@pytest.mark.parametrize('fault', ['missing-witness', 'changed-witness', 'symlink-witness', 'changed-profile', 'changed-generation', 'changed-bytes', 'pending-migration'])
def test_continuity_rejects_state_loss_or_change(associated, fault, capsys):
    data, root, generation, check = associated
    before = check.read(data)
    proof = root.parent / '.kot-q2-parent-continuity'
    generations = root / 'generations'
    if fault == 'missing-witness':
        proof.unlink()
    elif fault == 'changed-witness':
        proof.write_text('0' * 64 if check.witness != '0' * 64 else '1' * 64, encoding='ascii')
    elif fault == 'symlink-witness':
        outside = data.parent / 'outside'
        outside.write_bytes(proof.read_bytes())
        proof.unlink()
        proof.symlink_to(outside)
    elif fault == 'changed-profile':
        (root / 'profile-v1').write_text('87654321-1234-1234-1234-123456789abc', encoding='ascii')
    elif fault == 'changed-generation':
        other = generation[:65] + '87654321-1234-1234-1234-123456789abc'
        shutil.copytree(generations / generation, generations / other)
        (generations / 'active').write_text(other + '\n', encoding='ascii')
    elif fault == 'changed-bytes':
        (generations / generation / 'worker.js').write_bytes(b'changed')
    elif fault == 'pending-migration':
        (root / 'profile-migration-v1').touch()
    with pytest.raises((ValueError, RuntimeError)):
        require_same_parent_profile(before, check.read(data))
    assert check.witness not in capsys.readouterr().out


def test_continuity_never_overwrites_existing_witness(associated):
    data, root, _, check = associated
    proof = root.parent / '.kot-q2-parent-continuity'
    proof.write_text('f' * 64, encoding='ascii')
    with pytest.raises(FileExistsError):
        check.read(data)
    assert proof.read_text(encoding='ascii') == 'f' * 64
