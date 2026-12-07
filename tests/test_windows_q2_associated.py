"""Portable checks of orchestration and exact cleanup, not WinForms execution."""
from pathlib import Path
import subprocess
import pytest
from windows.local_tls import generate
import windows_q2_associated as harness


@pytest.mark.parametrize('platform,change', [('linux', {}), ('win32', {'GITHUB_ACTIONS': 'false'}),
    ('win32', {'RUNNER_ENVIRONMENT': 'self-hosted'}), ('win32', {'RUNNER_OS': 'Linux'}), ('win32', {'RUNNER_TEMP': ''})])
def test_refuse_non_hosted_runner(platform, change):
    env = dict(GITHUB_ACTIONS='true', RUNNER_ENVIRONMENT='github-hosted', RUNNER_OS='Windows',
               RUNNER_TEMP='fixture', LOCALAPPDATA='fixture', SystemRoot='fixture')
    with pytest.raises(RuntimeError, match='Disposable hosted Windows'):
        harness.require_runner(dict(env, **change), platform)
    harness.require_runner(env, 'win32')


@pytest.mark.parametrize('fault', ['body', 'import-timeout', 'import-unconfirmed', 'probe-unconfirmed', 'none'])
def test_trust_only_fixture_cert_and_cleanup_on_failure(tmp_path, monkeypatch, fault):
    identity = generate(tmp_path/'issuer', 'https://127.0.0.1:12345', '127.0.0.1')
    commands = []
    present = False
    def fake(action, supplied):
        nonlocal present
        assert supplied == identity
        commands.append(action)
        if action == 'add':
            present = True
            if fault == 'import-timeout':
                raise subprocess.TimeoutExpired('fixture-import', 90)
            if fault == 'import-unconfirmed':
                return False
        elif action == 'remove':
            present = False
        elif fault == 'probe-unconfirmed' and commands == ['probe', 'add', 'probe']:
            return False
        return present
    monkeypatch.setattr(harness, 'root_store', fake)
    def run():
        with harness.trusted_issuer(identity):
            assert present
            if fault == 'body':
                raise ValueError('synthetic failure')
            assert fault == 'none'
    if fault == 'none':
        run()
    else:
        with pytest.raises((ValueError, RuntimeError, subprocess.TimeoutExpired)):
            run()
    assert not present
    expected = ['probe', 'add', 'remove', 'probe'] if fault in ('import-timeout', 'import-unconfirmed') else ['probe', 'add', 'probe', 'remove', 'probe']
    assert commands == expected


def test_trust_rejects_bad_pin_foreign_issuer_and_preexisting_root(tmp_path, monkeypatch):
    identity = generate(tmp_path/'issuer', 'https://127.0.0.1:12345', '127.0.0.1')
    foreign = generate(tmp_path/'foreign', 'https://fixture.home.arpa:12345', '127.0.0.1')
    commands = []
    def fake(action, supplied):
        commands.append(action)
        return True
    monkeypatch.setattr(harness, 'root_store', fake)
    for value, error in [(dict(identity, sha256='0'*64), 'fingerprint mismatch'),
                         (foreign, 'constrained to loopback'), (identity, 'unexpectedly present')]:
        with pytest.raises(RuntimeError, match=error):
            with harness.trusted_issuer(value):
                pytest.fail('must not import')
    assert commands == ['probe']


@pytest.mark.parametrize('action,output,valid', [('probe', 'absent', True), ('add', 'present', True),
    ('remove', 'absent', True), ('add', 'absent', False), ('remove', 'present', False), ('probe', '', False)])
def test_root_store_requires_noninteractive_exact_receipt(tmp_path, monkeypatch, action, output, valid):
    identity = generate(tmp_path/'issuer', 'https://127.0.0.1:12345', '127.0.0.1')
    monkeypatch.setattr(harness, 'require_runner', lambda *a: None)
    monkeypatch.setenv('RUNNER_TEMP', str(tmp_path))
    monkeypatch.setenv('SystemRoot', str(tmp_path/'Windows'))
    def fake(args, **kw):
        assert args[1:4] == ['-NoProfile', '-NonInteractive', '-File']
        assert args[4].endswith('windows_q2_root.ps1')
        assert args[5:] == ['-Operation', action, '-CertificatePath', identity['trust'], '-ExpectedSha256', identity['sha256']]
        assert kw['check'] and kw['timeout'] == 90
        return subprocess.CompletedProcess(args, 0, output+'\n', '')
    monkeypatch.setattr(harness.subprocess, 'run', fake)
    if valid:
        assert harness.root_store(action, identity) == (output == 'present')
    else:
        with pytest.raises(RuntimeError, match='receipt|not confirmed'):
            harness.root_store(action, identity)



def test_root_store_refuses_certificate_outside_runner_temp(tmp_path, monkeypatch):
    identity = generate(tmp_path/'issuer', 'https://127.0.0.1:12345', '127.0.0.1')
    root = tmp_path/'runner'
    root.mkdir()
    monkeypatch.setattr(harness, 'require_runner', lambda *a: None)
    monkeypatch.setenv('RUNNER_TEMP', str(root))
    monkeypatch.setattr(harness.subprocess, 'run', lambda *a, **k: pytest.fail('must not launch PowerShell'))
    with pytest.raises(RuntimeError, match='outside runner temp'):
        harness.root_store('add', identity)


def test_trust_cleanup_failure_is_not_success(tmp_path, monkeypatch):
    identity = generate(tmp_path/'issuer', 'https://127.0.0.1:12345', '127.0.0.1')
    results = iter([False, True, True, False, True])
    monkeypatch.setattr(harness, 'root_store', lambda *a: next(results))
    with pytest.raises(RuntimeError, match='cleanup failed'):
        with harness.trusted_issuer(identity):
            pass


@pytest.mark.parametrize('result,code,valid', [('Windows associated phase passed: persist; browser=123\n', 0, True),
    ('Windows associated phase passed: offline; browser=123\n', 0, False),
    ('Windows associated phase passed: persist; browser=123\n', 1, False), ('', 0, False)])
def test_phase_requires_exact_receipt_and_browser_exit(monkeypatch, result, code, valid):
    calls = []
    class Process:
        returncode = code
        def communicate(self, timeout):
            return result, ''
    monkeypatch.setattr(harness.subprocess, 'Popen', lambda *a, **k: Process())
    def fake(name, *args, **kw):
        calls.append((name, args))
        return subprocess.CompletedProcess(args, 0, 'INFO: No tasks are running\n', '')
    monkeypatch.setattr(harness, 'tool', fake)
    if valid:
        harness.phase(Path('harness.dll'), Path('fixture.json'), 'persist')
        assert calls == [('tasklist', ('/FI', 'PID eq 123', '/FO', 'CSV', '/NH'))]
    else:
        with pytest.raises(RuntimeError):
            harness.phase(Path('harness.dll'), Path('fixture.json'), 'persist')
        assert not calls


def test_phase_refuses_lingering_browser_process(monkeypatch):
    class Process:
        returncode = 0
        def communicate(self, timeout):
            return 'Windows associated phase passed: persist; browser=123\n', ''
    monkeypatch.setattr(harness.subprocess, 'Popen', lambda *a, **k: Process())
    monkeypatch.setattr(harness, 'tool', lambda *a, **k: subprocess.CompletedProcess(a, 0, '"msedgewebview2.exe","123"\n', ''))
    clock = iter([0, 31])
    monkeypatch.setattr(harness.time, 'monotonic', lambda: next(clock))
    with pytest.raises(RuntimeError, match='browser process did not exit'):
        harness.phase(Path('harness.dll'), Path('fixture.json'), 'persist')


def test_switched_child_cold_start_uses_persisted_pairing():
    """Guard the native harness against confusing online and offline state."""
    source = (Path(__file__).parent / 'WindowsAssociated' / 'ParentLifecycle.cs').read_text(encoding='utf-8')
    child = source.split('string child = ', 1)[1].split(';', 1)[0]
    assert 'Saved + "?.paired===true&&"' in child
    assert "&&me.role==='child'&&paired===true" not in child
    assert 'Saved + "?.user.id===me.id&&"' in child
    assert '"OfflineWindow.fresh("' in child
    assert "t.title==='Other private routine'" in child
    assert '!document.querySelector(\'#main\').innerText.includes(\'Q2 routine\')' in child
    assert 'return await Is(child + "&&!offlineMode&&paired===true&&' in source
    assert 'if (!await Is(child + "&&offlineMode")) return false;' in source


def test_parent_click_waits_for_real_control_and_rechecks_state():
    """Execute the exact JS from the native harness, not a second implementation."""
    import re
    source = (Path(__file__).parent / 'WindowsAssociated' / 'ParentLifecycle.cs').read_text(encoding='utf-8')
    match = re.search(r'const string ClickScript = """(.*?)""";', source, re.S)
    assert match, 'The UI transition must check readiness and click in one evaluation'
    script = r'''
const assert = require('node:assert/strict');
const click = eval(process.argv[1]);
let ready = false, button = null, field = null, count = 0;
global.document = {querySelector: s => s === '#pair-token' ? field : button};
const perform = (token = null) => click(() => ready, '#target', token);
assert.equal(perform(), false); // session not ready
ready = true;
assert.equal(perform(), false); // session ready but render not finished
button = {isConnected: true, disabled: true, closest: () => null, click: () => count++};
assert.equal(perform(), false);
button.disabled = false;
button.isConnected = false;
assert.equal(perform(), false);
button.isConnected = true;
button.closest = () => ({});
assert.equal(perform(), false); // hidden header
button.closest = () => null;
ready = false;
assert.equal(perform(), false); // identity/connection changed before click
ready = true;
assert.equal(perform('synthetic'), false); // pairing field absent
field = {isConnected: true, disabled: false, form: {}, value: ''};
button.form = {};
assert.equal(perform('synthetic'), false); // wrong form
button.form = field.form;
assert.equal(count, 0);
assert.equal(perform('synthetic'), true);
assert.equal(field.value, 'synthetic');
assert.equal(count, 1);
assert.equal(perform(), true);
assert.equal(count, 2);
button.click = () => { throw Error('unexpected action failure'); };
assert.throws(() => perform(), /unexpected action failure/);
'''
    subprocess.run(['node', '-e', script, match.group(1).strip()], check=True, timeout=15)
    # The lifecycle never advances a UI step until the atomic action succeeds.
    assert 'if (!await TryClick(' in source
    assert 'await Click(' not in source
    assert 'if (!await TryClick(ParentStored + availability' in source
    assert 'return await TryClick(' in source
    assert '"#pair-form button", token)' in source
