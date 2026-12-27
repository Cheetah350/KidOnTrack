from pathlib import Path
import struct

import pytest

from windows import installer_build as build


def fake_pe(path, machine=0x8664):
    path.parent.mkdir(parents=True, exist_ok=True)
    header = bytearray(64)
    header[:2] = b'MZ'
    struct.pack_into('<I', header, 60, 64)
    path.write_bytes(header + b'PE\x00\x00' + struct.pack('<H', machine))


@pytest.fixture
def publish(tmp_path, monkeypatch):
    monkeypatch.setattr(build, 'ROOT', tmp_path)
    for name in build.NOTICES:
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(name, encoding='utf-8')
    def make(role):
        root = tmp_path / 'out' / role
        for name in build.ROLES[role]:
            fake_pe(root / name)
        for name in build.NOTICES:
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_bytes((tmp_path / name).read_bytes())
        return root
    return make


@pytest.mark.parametrize('role', build.ROLES)
def test_independent_publish(publish, role):
    assert build.validate_publish(publish(role), role)


@pytest.mark.parametrize('name', ['.env', 'config.json', 'data/family.sqlite', 'server-key.pem', 'WebView/cache.bin'])
def test_profile_refused(publish, name):
    root = publish('server')
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b'synthetic')
    with pytest.raises(ValueError, match='profile data'):
        build.validate_publish(root, 'server')


def test_mixed_roles_refused(publish):
    root = publish('server')
    fake_pe(root / build.ROLES['client'][0])
    with pytest.raises(ValueError, match='Mixed'):
        build.validate_publish(root, 'server')


def test_wrong_architecture_refused(publish):
    root = publish('client')
    fake_pe(root / build.ROLES['client'][0], 0x14c)
    with pytest.raises(ValueError, match='x64 executable'):
        build.validate_publish(root, 'client')


def test_incomplete_companion_refused(publish):
    root = publish('client')
    (root / build.ROLES['client'][1]).unlink()
    with pytest.raises(ValueError, match='x64 executable'):
        build.validate_publish(root, 'client')


def test_notice_mismatch_refused(publish):
    root = publish('server')
    (root / 'LICENSE').write_text('wrong')
    with pytest.raises(ValueError, match='license notice'):
        build.validate_publish(root, 'server')


def test_redirected_entry_refused(publish, tmp_path):
    root = publish('client')
    target = tmp_path / 'elsewhere'
    target.mkdir()
    try:
        (root / 'redirected').symlink_to(target, target_is_directory=True)
    except OSError:
        pytest.skip('Creating a symlink is not permitted on this host')
    with pytest.raises(ValueError, match='Redirected'):
        build.validate_publish(root, 'client')


def test_compile_requires_windows_and_explicit_compiler(publish, tmp_path, monkeypatch):
    publish('server')
    monkeypatch.setattr(build.os, 'name', 'posix')
    # No compiler subprocess can be invoked in the isolated non-Windows test.
    monkeypatch.setattr(build.subprocess, 'run', lambda *a, **k: pytest.fail('unexpected execution'))
    assert build.main(['--role', 'server', '--compiler', str(tmp_path / 'ISCC.exe')]) == 1



def test_nested_dependency_data_allowed(publish):
    root = publish('server')
    asset = root / 'KidOnTrack.Backend' / '_internal' / 'package' / 'data' / 'config.json'
    asset.parent.mkdir(parents=True)
    asset.write_text('{}')
    assert build.validate_publish(root, 'server')


def test_parent_link_refused(publish, tmp_path):
    root = publish('client')
    redirect = tmp_path / 'redirect'
    try:
        redirect.symlink_to(root.parent, target_is_directory=True)
    except OSError:
        pytest.skip('Creating a symlink is not permitted on this host')
    with pytest.raises(ValueError, match='redirected'):
        build.validate_publish(redirect / 'client', 'client')


def test_directory_access_failure_propagates(publish, monkeypatch):
    root = publish('server')
    original = Path.iterdir
    def unreadable(path):
        if path.name == 'KidOnTrack.Backend':
            raise PermissionError('synthetic unreadable directory')
        return original(path)
    monkeypatch.setattr(Path, 'iterdir', unreadable)
    with pytest.raises(PermissionError):
        build.validate_publish(root, 'server')


@pytest.mark.parametrize('name', ['CON.txt', 'x. ', 'NUL', 'LPT¹.txt', 'bad:stream', 'COM1 .txt'])
def test_unsafe_windows_name(name):
    with pytest.raises(ValueError, match='Unsafe Windows'):
        build.validate_name(name)


@pytest.mark.parametrize('name', ['profile/settings.json', 'nested/family.sqlite-journal',
                                  'nested/family.sqlite3-journal', 'nested/family.db-journal'])
def test_extra_profile_refused(publish, name):
    root = publish('server')
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('synthetic')
    with pytest.raises(ValueError, match='profile data'):
        build.validate_publish(root, 'server')


def test_case_insensitive_collision(publish):
    root = publish('server')
    first, second = root / 'asset.txt', root / 'ASSET.TXT'
    first.touch()
    if second.exists():
        pytest.skip('Case-insensitive test filesystem')
    second.touch()
    with pytest.raises(ValueError, match='collision'):
        build.validate_publish(root, 'server')


def test_uppercase_opposite_role_refused(publish):
    root = publish('server')
    fake_pe(root / 'KIDONTRACK.CLIENT.EXE')
    with pytest.raises(ValueError, match='Mixed'):
        build.validate_publish(root, 'server')


def test_grandparent_link_refused(publish, tmp_path):
    root = publish('client')
    redirect = tmp_path / 'outer'
    try:
        redirect.symlink_to(tmp_path, target_is_directory=True)
    except OSError:
        pytest.skip('Creating a symlink is not permitted on this host')
    with pytest.raises(ValueError, match='redirected'):
        build.validate_publish(redirect / 'out' / root.name, 'client')


def test_required_http_ece_notice_cannot_be_omitted(publish):
    root = publish('server')
    (root / 'licenses/http_ece-1.2.1.txt').unlink()
    with pytest.raises(ValueError, match='license notice'):
        build.validate_publish(root, 'server')


def test_installer_validation_cannot_omit_frozen_evidence(publish, monkeypatch):
    root = publish('server')
    calls = []

    def refuse(path, role):
        calls.append((path, role))
        raise ValueError('Missing frozen evidence')

    monkeypatch.setattr(build, 'run_path', lambda _: {'verify_staged': refuse})
    monkeypatch.setattr(build.subprocess, 'run', lambda *a, **k: pytest.fail('unexpected execution'))
    assert build.main(['--role', 'server']) == 1
    assert calls == [(root, 'server')]


@pytest.mark.parametrize('roles, expected', [
    (('server',), ['server']), (('client',), ['client']),
    (('server', 'client'), ['server', 'client', 'setup']),
])
def test_unified_build_uses_exact_fresh_role_packages(publish, monkeypatch, roles, expected):
    import hashlib
    for role in roles:
        publish(role)
    calls = []

    def compiler(command, *, cwd, check):
        assert cwd == build.ROOT and check
        target = Path(command[-1]).stem
        if target == 'setup':
            assert command[1:-1] == [
                '/D' + name.title() + 'Digest=' + hashlib.sha256(name.encode()).hexdigest()
                for name in ('server', 'client')]
        else:
            assert command[1:-1] == ['/DValidatedPublish=1']
        output = cwd / 'out' / 'installers' / f'KidOnTrack-{target.title()}-0.9RC1-x64-unsigned.exe'
        output.write_bytes(target.encode())
        calls.append(target)

    monkeypatch.setattr(build.subprocess, 'run', compiler)
    build.compile_installers('ISCC.exe', roles)
    assert calls == expected


def test_unified_build_refuses_a_stale_inner_package(publish, monkeypatch):
    for role in build.ROLES:
        publish(role)
    output = build.ROOT / 'out' / 'installers'
    output.mkdir()
    (output / 'KidOnTrack-Server-0.9RC1-x64-unsigned.exe').write_bytes(b'stale')
    calls = []
    monkeypatch.setattr(build.subprocess, 'run', lambda command, **kw: calls.append(Path(command[-1]).stem))
    with pytest.raises(ValueError, match='unchanged'):
        build.compile_installers('ISCC.exe', tuple(build.ROLES))
    assert calls == ['server']


def test_unified_build_validates_both_trees_before_compilation(publish, monkeypatch):
    publish('server')
    client = publish('client')
    (client / 'config.json').write_text('{}')
    monkeypatch.setattr(build.subprocess, 'run', lambda *args, **kw: pytest.fail('unexpected execution'))
    assert build.main(['--compiler', str(build.ROOT / 'ISCC.exe')]) == 1


def test_launcher_has_localized_fixed_choices_and_opt_in_launch():
    import re
    script = (build.ROOT / 'windows/installers/setup.iss').read_text(encoding='utf-8-sig')
    assert 'PrivilegesRequired=lowest' in script and 'Uninstallable=no' in script
    assert 'CreateAppDir=no' in script and 'CloseApplications=no' in script
    messages = set(re.findall(r"CustomMessage\('(\w+)'\)|\{cm:(\w+)\}", script))
    for language in ['en', 'fr', 'nl', 'de']:
        for left, right in messages:
            assert re.search(rf'^{language}\.{left or right}=\S', script, re.MULTILINE)
    assert script.count('Flags: postinstall unchecked nowait skipifsilent') == 2
    assert script.count('Flags: dontcopy') == 2
    assert "Existing('Client')" in script and script.index("Existing('Client')") < script.index("InstallRole('Server'")
    assert script.index('GetSHA256OfFile(Path)') < script.index('Exec(Path,')
    assert 'ewWaitUntilTerminated' in script and 'ExitCode = 0' in script
    assert "if (WizardSilent or (Requested <> ''))" in script
    assert 'RegWrite' not in script and '[Registry]' not in script
