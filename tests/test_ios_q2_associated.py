"""Portable iOS orchestration tests. No XCTest, Simulator or Keychain here."""
from contextlib import contextmanager
import json
from pathlib import Path
import plistlib
import ssl
import threading
from subprocess import CompletedProcess, TimeoutExpired, CalledProcessError
from urllib.error import HTTPError
from urllib.request import build_opener, HTTPSHandler, ProxyHandler, Request

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import serialization
from windows.local_tls import generate
import ios_q2_associated as harness


@pytest.mark.parametrize('platform,change', [('linux', {}), ('darwin', {'GITHUB_ACTIONS': 'false'}),
    ('darwin', {'RUNNER_ENVIRONMENT': 'self-hosted'}), ('darwin', {'RUNNER_OS': 'Linux'}), ('darwin', {'RUNNER_TEMP': ''})])
def test_refuse_non_hosted_runner(platform, change):
    env = dict(GITHUB_ACTIONS='true', RUNNER_ENVIRONMENT='github-hosted', RUNNER_OS='macOS', RUNNER_TEMP='fixture')
    with pytest.raises(RuntimeError, match='Disposable hosted iOS'):
        harness.require_runner(dict(env, **change), platform)
    harness.require_runner(env, 'darwin')


@pytest.mark.parametrize('v2', [False, True])
def test_xctestrun_config_targets_only_ui_test_environment(tmp_path, v2):
    target = {'TestBundlePath': '__TESTHOST__/PlugIns/'+harness.TARGET+'.xctest',
              'EnvironmentVariables': {'existing': 'kept'}, 'UITargetAppEnvironmentVariables': {'app': 'unchanged'}}
    other = {'TestBundlePath': '__TESTROOT__/Other.xctest'}
    source, dest = tmp_path/'base.xctestrun', tmp_path/'test.xctestrun'
    data = {'TestConfigurations': [{'TestTargets': [target, other]}]} if v2 else {'target': target, 'other': other}
    source.write_bytes(plistlib.dumps(data))
    harness.configure_xctestrun(source, dest, {'KOT_Q2_CONTROL': 'fixture'})
    result = plistlib.loads(dest.read_bytes())
    updated = result['TestConfigurations'][0]['TestTargets'][0] if v2 else result['target']
    assert updated['EnvironmentVariables'] == {'existing': 'kept', 'KOT_Q2_CONTROL': 'fixture'}
    assert updated['UITargetAppEnvironmentVariables'] == {'app': 'unchanged'}
    assert plistlib.loads(source.read_bytes()) == data
    with pytest.raises(RuntimeError, match='collision'):
        harness.configure_xctestrun(dest, tmp_path/'collision.xctestrun', {'KOT_Q2_CONTROL': 'changed'})


@pytest.mark.parametrize('count', [0, 2])
def test_xctestrun_refuses_ambiguous_test_target(tmp_path, count):
    source = tmp_path/'base.xctestrun'
    source.write_bytes(plistlib.dumps({'TestConfigurations': [{'TestTargets': [
        {'TestBundlePath': '__TESTROOT__/'+harness.TARGET+'.xctest'} for _ in range(count)]}]}))
    with pytest.raises(RuntimeError, match='exactly one'):
        harness.configure_xctestrun(source, tmp_path/'out.xctestrun', {})


class FamilyDouble:
    def __init__(self):
        self.live = False
        self.done = False
        self.revoked = False
        self.calls = []
    @contextmanager
    def online(self):
        assert not self.live
        self.live = True
        self.calls.append('start')
        try:
            yield
        finally:
            self.live = False
            self.calls.append('stop')
    def offline(self):
        assert not self.live
    def associated_device(self):
        assert self.live
        return 'synthetic-device'
    def completed(self, expected=False, op=None):
        assert self.done is expected
        if expected:
            assert op in (None, 'synthetic-operation')
            return 'synthetic-operation'
        assert op is None
    def refresh_acknowledged(self, device):
        assert self.live and self.done and device == "synthetic-device"
    def revoke(self, device):
        assert self.live and self.done and device == 'synthetic-device'
        self.revoked = True


class RecoveryDouble:
    def __init__(self):
        self.calls = []
    def transition(self, name):
        self.calls.append(name)


def test_controller_requires_all_ordered_receipts():
    f = FamilyDouble()
    recovery = RecoveryDouble()
    c = harness.Controller(f, lambda: recovery)
    c.start()
    for phase in harness.PHASES:
        if phase == 'replayed':
            f.done = True
        c.transition(phase)
    assert c.finished and f.revoked and c.op == 'synthetic-operation'
    assert f.calls == ['start', 'stop', 'start', 'stop', 'start', 'stop']
    assert recovery.calls == ['recoverMarker', 'recoverCorrupt', 'recoverEvicted', 'verifyRecovery']


def test_controller_fails_closed_on_out_of_order_or_missing_commit():
    c = harness.Controller(FamilyDouble())
    c.start()
    try:
        with pytest.raises(RuntimeError, match='Unexpected synthetic phase'):
            c.transition('offline')
        with pytest.raises(RuntimeError, match='Unexpected synthetic phase'):
            c.transition('associated')
        assert not c.finished
    finally:
        c.close()
    f = FamilyDouble()
    c = harness.Controller(f, RecoveryDouble)
    c.start()
    try:
        for phase in harness.PHASES[:harness.PHASES.index('replayed')]:
            c.transition(phase)
        with pytest.raises(AssertionError):
            c.transition('replayed')
        assert not c.finished and not f.revoked
    finally:
        c.close()


def test_control_tls_and_authentication(tmp_path):
    identity = generate(tmp_path/'issuer', 'https://127.0.0.1:12345', '127.0.0.1')
    cert = x509.load_der_x509_certificate(Path(identity['trust']).read_bytes())
    trust = ssl.create_default_context(cadata=cert.public_bytes(serialization.Encoding.PEM).decode('ascii'))
    client = build_opener(ProxyHandler({}), HTTPSHandler(context=trust))
    c = harness.Controller(FamilyDouble())
    c.start()
    try:
        with harness.control_server(c, identity) as (origin, nonce):
            def post(name, key):
                req = Request(origin+'/'+name, method='POST', headers={'X-Kot-Phase': key})
                with client.open(req, timeout=5) as response:
                    return response.status
            with pytest.raises(HTTPError) as error:
                post('associated', 'wrong')
            assert error.value.code == 403 and c.next == 0
            assert post('associated', nonce) == 204 and c.next == 1
            assert post('offline', nonce) == 204 and c.listener is None
            with pytest.raises(HTTPError) as error:
                post('offline', nonce)
            assert error.value.code == 500 and c.failed and not c.finished
    finally:
        c.close()


def test_only_new_simulator_receives_ca_and_is_deleted(tmp_path, monkeypatch):
    template = '12345678-1234-1234-1234-123456789abc'
    created = '12345678-1234-1234-1234-123456789abd'
    runtime = 'com.apple.CoreSimulator.SimRuntime.iOS-18-5'
    kind = 'com.apple.CoreSimulator.SimDeviceType.iPhone-16'
    identity = generate(tmp_path/'issuer', 'https://127.0.0.1:12345', '127.0.0.1')
    calls = []
    def fake(*args, **kw):
        calls.append(args)
        if args[2] == 'list':
            output = json.dumps({'devices': {runtime: [{'udid': template, 'deviceTypeIdentifier': kind, 'state': 'Shutdown'}]}})
        elif args[2] == 'create':
            output = created+'\n'
        else:
            output = ''
        return CompletedProcess(args, 0, output, '')
    monkeypatch.setattr(harness.smoke, 'run', fake)
    with pytest.raises(ValueError, match='synthetic failure'):
        with harness.simulator(template, identity) as device:
            assert device == created
            raise ValueError('synthetic failure')
    assert calls[-3:] == [('xcrun', 'simctl', 'keychain', created, 'add-root-cert', identity['trust']),
                         ('xcrun', 'simctl', 'shutdown', created), ('xcrun', 'simctl', 'delete', created)]
    assert all(template not in call for call in calls)


@pytest.mark.parametrize('fault', ['once', 'twice', 'nonzero', 'body-timeout'])
def test_simulator_root_timeout_replaces_only_disposable_device(tmp_path, monkeypatch, fault):
    template = '12345678-1234-1234-1234-123456789abc'
    created = ['12345678-1234-1234-1234-123456789ab'+suffix for suffix in 'de']
    runtime = 'com.apple.CoreSimulator.SimRuntime.iOS-18-5'
    kind = 'com.apple.CoreSimulator.SimDeviceType.iPhone-16'
    identity = generate(tmp_path/'issuer', 'https://127.0.0.1:12345', '127.0.0.1')
    calls = []
    def fake(*args, **kw):
        calls.append(args[2:])
        output = ''
        if args[2] == 'list':
            output = json.dumps({'devices': {runtime: [{'udid': template, 'deviceTypeIdentifier': kind, 'state': 'Booted'}]}})
        elif args[2] == 'create':
            output = created[sum(c[0] == 'create' for c in calls)-1]+'\n'
        elif args[2] == 'keychain':
            assert kw['timeout'] == 180
            if fault == 'nonzero':
                raise CalledProcessError(1, args)
            if fault == 'twice' or (fault == 'once' and args[3] == created[0]):
                raise TimeoutExpired(args, 180)
        return CompletedProcess(args, 0, output, '')
    monkeypatch.setattr(harness.smoke, 'run', fake)
    if fault == 'once':
        with harness.simulator(template, identity) as device:
            assert device == created[1]
    else:
        with pytest.raises(CalledProcessError if fault == 'nonzero' else TimeoutExpired):
            with harness.simulator(template, identity) as device:
                assert fault == 'body-timeout' and device == created[0]
                raise TimeoutExpired('XCTest', 900)
    assert calls[1] == ('shutdown', template)
    assert [c[1] for c in calls if c[0] == 'delete'] == (created if fault in ('once', 'twice') else created[:1])
    assert not any(c[0] != 'shutdown' and template in c for c in calls)
    if fault in ('once', 'twice'):
        assert calls.index(('delete', created[0])) < next(i for i,c in enumerate(calls) if c[0] == 'bootstatus' and c[1] == created[1])



def test_simulator_bad_pin_does_not_shutdown_or_create(tmp_path, monkeypatch):
    template = '12345678-1234-1234-1234-123456789abc'
    runtime = 'com.apple.CoreSimulator.SimRuntime.iOS-18-5'
    identity = generate(tmp_path/'issuer', 'https://127.0.0.1:12345', '127.0.0.1')
    def fake(*args, **kw):
        assert args[2] == 'list'
        output = json.dumps({'devices': {runtime: [{'udid': template, 'deviceTypeIdentifier': 'com.apple.CoreSimulator.SimDeviceType.iPhone-16', 'state': 'Booted'}]}})
        return CompletedProcess(args, 0, output, '')
    monkeypatch.setattr(harness.smoke, 'run', fake)
    with pytest.raises(RuntimeError, match='fingerprint mismatch'):
        with harness.simulator(template, dict(identity, sha256='0'*64)):
            pytest.fail('must not create')


def test_ui_labels_cover_approved_locales():
    root = Path(__file__).resolve().parents[1] / 'kidontrack/static/locales'
    labels = harness.ui_labels(root)
    assert set(labels) == {'Associer', 'offline_storage_error', 'Identifiant', 'Terminer', 'Annuler', 'pending_sync', 'Mot de passe'}
    for key, english, french in [('Associer', 'Pair', 'Associer'),
                                 ('offline_storage_error', 'Local storage unavailable', 'Stockage local indisponible'),
                                 ('Identifiant', 'Username', 'Identifiant'), ('Terminer', 'Complete', 'Terminer'),
                                 ('Annuler', 'Cancel', 'Annuler'), ('pending_sync', 'pending change(s)', 'modification(s) à synchroniser'),
                                 ('Mot de passe', 'Password', 'Mot de passe')]:
        assert english in labels[key]
        assert french in labels[key]
        assert 1 <= len(labels[key]) <= 34 and labels[key] == sorted(set(labels[key]))


@pytest.mark.parametrize('bad', ['inventory', 'missing', 'empty', 'wrong-type', 'missing-task', 'missing-pending', 'missing-password'])
def test_ui_labels_fail_closed_on_invalid_dictionary(tmp_path, bad):
    root = Path(__file__).resolve().parents[1] / 'kidontrack/static/locales'
    manifest = json.loads((root / 'manifest.json').read_text(encoding='utf-8'))
    for item in manifest['languages']:
        (tmp_path / (item['code'] + '.json')).write_text(json.dumps({
            'Associer': 'Pair', 'offline_storage_error': 'Storage unavailable', 'Identifiant': 'Username',
            'Terminer': 'Complete', 'Annuler': 'Cancel', 'pending_sync': 'pending change(s)', 'Mot de passe': 'Password'}), encoding='utf-8')
    if bad == 'inventory':
        manifest['languages'].pop()
    else:
        code = manifest['languages'][0]['code']
        file = tmp_path / (code + '.json')
        value = json.loads(file.read_text())
        if bad in ('missing', 'missing-task', 'missing-pending', 'missing-password'):
            del value[{'missing': 'Associer', 'missing-task': 'Terminer', 'missing-pending': 'pending_sync', 'missing-password': 'Mot de passe'}[bad]]
        elif bad == 'empty':
            value['Associer'] = ' '
        else:
            value['Associer'] = 1
        file.write_text(json.dumps(value))
    (tmp_path / 'manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
    with pytest.raises(ValueError):
        harness.ui_labels(tmp_path)


def test_ui_receipts_allow_only_fixed_stages_and_structural_diagnostics():
    safe = ['Q2 UI: TLS preflight passed', 'Q2 UI: exact invitation entered',
            'Q2 UI: connection submitted', 'Q2 UI: WebView created',
            'Q2 UI: exact pairing form ready', 'Q2 UI: associated dashboard ready',
            'Q2 UI: offline task ready', 'Q2 UI: offline task queued', 'Q2 UI: offline task persisted',
            'Q2 UI: reconnected dashboard ready', 'Q2 UI: revoked login ready', 'Q2 UI: revoked offline login ready',
            'Q2 UI: diagnostic phase=associate, online=0, completed=0, offline=0, pending=0, title=2, other=0, login=0, native=false, alerts=0',
            'Q2 UI: diagnostic setup=true, connect=false, web=false, alerts=1',
            'Q2 UI: diagnostic fields=2, exact=1, buttons=1, storageError=0, login=0, alerts=0']
    noise = ['Typed a synthetic invitation', 'Q2 UI: diagnostic token=synthetic-secret',
             'Q2 UI: diagnostic fields=2, exact=1, buttons=1, storageError=0, login=0, alerts=0 token=synthetic-secret',
             'Q2 UI: diagnostic phase=secret, online=0, completed=0, offline=0, pending=0, title=2, other=0, login=0, native=false, alerts=0',
             'Q2 UI: TLS preflight passed synthetic-secret', 'Q2 UI: diagnostic setup=maybe, connect=false, web=false, alerts=0']
    assert harness.ui_receipts('\n'.join(noise + ['  '+line for line in safe] + noise)) == safe



def test_parent_ui_receipts_are_strict_and_value_free():
    safe = ['Q2 parent UI: parent associated UI', 'Q2 parent UI: parent offline read-only',
            'Q2 parent UI: step persist.terminate', 'Q2 parent UI: step persist.launch',
            'Q2 parent UI: step persist.documentReady', 'Q2 parent UI: step persist.planningVisible',
            'Q2 parent UI: step persist.dashboardReady', 'Q2 parent UI: step persist.verifyDraft',
            *['Q2 parent UI: step offline.' + stage for stage in
              ('fieldLocate', 'fieldTap', 'fieldTapped', 'keyboardWait', 'keyboardReady', 'draftTyped', 'draftVerified')],
            *['Q2 parent UI: step reconnect.' + stage for stage in
              ('cancelTap', 'cancelTapped', 'editorClosed', 'logoutTap', 'logoutTapped', 'loginReady', 'pairOpenTapped', 'codeLocate', 'codeTapped', 'switchKeyboardWait', 'switchKeyboardReady', 'switchCodeTyped', 'switchCodeVerified', 'pairSubmitted', 'childReady')],
            'Q2 UI: diagnostic phase=reconnect, switchBits=010101010101010',
            'Q2 UI: diagnostic phase=persist, bits=110100010101',
            'Q2 parent UI: parent draft absent after restart',
            'Q2 parent UI: stopStateVerified', 'Q2 parent UI: persistHTTP204Verified',
            'Q2 parent UI: cleanupEntered', 'Q2 parent UI: cleanupAppFinished', 'Q2 parent UI: cleanupFinished',
            'Q2 parent checkpoint: parentPersist status=204',
            'Q2 parent checkpoint: parentPersist urlError=-1005',
            'Q2 parent checkpoint: parentPersist otherError']
    noise = ['Q2 parent UI: step persist.unknown', 'Q2 parent UI: step secret.launch',
             'Q2 parent UI: step persist.launch invitation=secret',
             'Q2 parent UI: step reconnect.logoutTapped synthetic-secret',
             'Q2 UI: diagnostic phase=reconnect, switchBits=010101010101010 secret',
             'Q2 UI: diagnostic phase=reconnect, switchBits=01010101010101',
             'Q2 UI: diagnostic phase=reconnect, switchBits=0101010101010101',
             'Q2 UI: diagnostic phase=reconnect, switchBits=01010101010101x',
             'Q2 UI: diagnostic phase=offline, switchBits=010101010101010',
             'Q2 UI: diagnostic phase=persist, bits=1101000101010',
             'Q2 UI: diagnostic phase=persist, bits=11010001010x',
             'Q2 UI: diagnostic phase=persist, bits=110100010101 token=secret',
             'Q2 parent UI: parent draft absent after restart secret',
             'Q2 parent UI: cleanupFinished token=secret', 'Q2 parent checkpoint: secret status=204',
             'Q2 parent checkpoint: parentPersist status=204 secret',
             'Q2 parent checkpoint: parentPersist urlError=https://secret',
             'Q2 parent checkpoint: parentPersist status=1234']
    assert harness.parent_ui_receipts('\n'.join(noise + ['  '+line for line in safe] + noise)) == safe


def test_native_receipts_reject_raw_log_values():
    allowed = ['vault-read -25300', 'vault-read -34018', 'transport-created', 'transport-init-failed',
               'navigation-started', 'navigation-committed', 'navigation-finished', 'navigation-failed',
               'document-served', 'transport-script-served', 'app-script-served', 'resource-rejected',
               'resource-failed', 'bridge-rejected', 'storage-ready', 'document-probe 1111100000',
               'document-probe-unavailable', 'dashboard-probe 1001000000',
               'parent-probe 11111110000001', 'parent-probe-unavailable',
               'logout-bridge-admitted', 'logout-storage-rejected', 'logout-drain-started', 'logout-drain-finished', 'logout-request-started', 'logout-vault-cleared', 'logout-fetch-failed',
               'pairing-bridge-admitted', 'pairing-storage-rejected', 'pairing-reservation-rejected',
               'pairing-drain-started', 'pairing-drain-finished', 'pairing-request-started',
               'pairing-vault-set', 'pairing-fetch-failed', 'login-reservation-rejected',
               'auth-probe 1000110011', 'auth-probe-unavailable']
    def record(event, subsystem='org.kidontrack.app', category='signed-startup'):
        return {'eventMessage': event, 'subsystem': subsystem, 'category': category}
    noise = [record('logout-bridge-admitted synthetic-secret'), record('logout-unknown'),
             record('pairing-bridge-admitted synthetic-secret'), record('pairing-token-secret'),
             record('auth-probe 1000110011 synthetic-secret'), record('auth-probe 100011001'),
             record('auth-probe 100011001x'), record('auth-probe 10001100110'),
             record('vault-read synthetic-secret'), record('document-probe 1111100000 synthetic-secret'),
             record('https://fixture.invalid/#pair=synthetic-secret'), record('storage-ready', 'other'),
             record('storage-ready', category='other'), record('document-probe 1111'), record('dashboard-probe 1001000000 synthetic-secret'), record('parent-probe 11111110000001 secret'), record('parent-probe 1111111000000'), record(None), None]
    assert harness.native_receipts(json.dumps(noise + [record(event) for event in allowed])) == allowed
    assert len(harness.native_receipts(json.dumps([record('storage-ready')]*150))) == 120
    with pytest.raises(ValueError):
        harness.native_receipts('{}')


@pytest.mark.parametrize('fault', ['none', 'timeout', 'invalid', 'empty'])
def test_native_diagnostic_reads_only_dedicated_simulator(monkeypatch, capsys, fault):
    device = '12345678-1234-1234-1234-123456789abc'
    def fake(*args, **kw):
        assert args[:5] == ('xcrun', 'simctl', 'spawn', device, 'log')
        assert args[5:] == ('show', '--last', '20m', '--style', 'json', '--predicate',
                            'subsystem == "org.kidontrack.app" AND category == "signed-startup"')
        assert kw['timeout'] == 60
        if fault == 'timeout':
            raise TimeoutExpired(args, 60)
        output = 'synthetic-private-log' if fault == 'invalid' else json.dumps([] if fault == 'empty' else [
            {'eventMessage': 'vault-read -34018', 'subsystem': 'org.kidontrack.app', 'category': 'signed-startup'},
            {'eventMessage': 'synthetic-private-log', 'subsystem': 'org.kidontrack.app', 'category': 'signed-startup'}])
        return CompletedProcess(args, 0, output, '')
    monkeypatch.setattr(harness.smoke, 'run', fake)
    harness.report_native_startup(device)
    expected = 'Q2 native: vault-read -34018' if fault == 'none' else ('Q2 native startup diagnostics empty' if fault == 'empty' else 'Q2 native startup diagnostics unavailable')
    assert capsys.readouterr().out.strip() == expected


def test_associated_simulator_build_uses_adhoc_signing_only_for_native_fixture():
    workflow = (Path(__file__).resolve().parents[1] / '.github/workflows/ios.yml').read_text()
    build = workflow.split('name: Build signed app and associated UI test runner', 1)[1].split('name: Exercise associated iOS lifecycle', 1)[0]
    assert 'CODE_SIGNING_ALLOWED=YES CODE_SIGNING_REQUIRED=YES CODE_SIGN_IDENTITY=-' in build
    assert '/usr/bin/codesign --verify --deep --strict' in build
    assert 'CODE_SIGNING_ALLOWED=NO' not in build
    assert workflow.count('CODE_SIGN_IDENTITY=-') == 1
    assert 'CODE_SIGNING_ENTITLEMENTS=' not in build


def test_controller_refuses_reconnect_after_failed_recovery():
    class Broken(RecoveryDouble):
        def transition(self, name):
            raise ValueError('Synthetic damaged store')
    f = FamilyDouble()
    c = harness.Controller(f, Broken)
    c.start()
    try:
        for phase in ('associated', 'offline', 'persist'):
            c.transition(phase)
        with pytest.raises(ValueError):
            c.transition('recoverMarker')
        assert not f.live and not c.finished
        with pytest.raises(RuntimeError, match='Unexpected synthetic phase'):
            c.transition('reconnect')
    finally:
        c.close()


def test_parent_failure_classification_never_returns_raw_values():
    output = '\n'.join([
        'error: Multiple matching elements found for synthetic-secret',
        'error: XCTAssertTrue failed - Administrative editor unexpectedly restored: synthetic-value',
        'Waiting for Parent planning visible',
        'error: Failed to get matching snapshot for synthetic-token',
        'error: unrelated synthetic secret'])
    assert harness.parent_failure_categories(output) == ['ambiguous-element', 'editor-restored', 'snapshot-unavailable']
    assert harness.parent_failure_categories('Checking Offline draft must not persist') == []
    for label, category in [('Routine name available', 'field-unavailable'),
                            ('Routine editor keyboard ready', 'keyboard-not-ready'),
                            ('Exact offline draft entered', 'draft-not-entered'),
                            ('Cancel the empty online editor', 'cancel-unavailable'),
                            ('Online editor dismissed', 'editor-not-dismissed'),
                            ('Parent explicit logout', 'logout-unavailable'),
                            ('Logged out and private planning absent', 'login-not-restored'),
                            ('Open child association form', 'association-form-unavailable'),
                            ('Child association input', 'association-input-unavailable'),
                            ('Child association keyboard ready', 'association-keyboard-unavailable'),
                            ('Exact switched invitation entered', 'association-token-mismatch'),
                            ('Child association action', 'association-submit-unavailable'),
                            ('Other child only', 'child-switch-unverified')]:
        assert harness.parent_failure_categories('error: ' + label + ' synthetic-secret') == [category]
        assert harness.parent_failure_categories('Waiting for ' + label) == []


@pytest.mark.parametrize('outcome', ['Passed', 'Failed', 'synthetic-secret'])
def test_parent_failure_summary_only_fixed_categories(tmp_path, monkeypatch, capsys, outcome):
    bundle = tmp_path/'parent.xcresult'
    method = 'testParentLifecycle'
    identifier = 'AssociatedLifecycle/'+method+'()'
    calls = []
    def fake(args, **kw):
        assert args[:4] == ['xcrun', 'xcresulttool', 'get', 'test-results']
        assert args[5:7] == ['--path', str(bundle)] and kw['timeout'] == 30
        command = args[4]
        calls.append(command)
        if command == 'summary':
            data = {'testFailures': [
                {'failureText': 'XCTAssertTrue failed - Offline draft must not persist synthetic-secret'},
                {'failureText': 'unrecognized synthetic-token'}]}
        elif command == 'tests':
            data = {'testNodes': [{'nodeType': 'Test Suite', 'name': 'synthetic-secret', 'children': [
                {'nodeType': 'Test Case', 'nodeIdentifier': identifier+'suffix', 'result': 'Failed'},
                {'nodeType': 'Test Case', 'nodeIdentifier': identifier, 'result': outcome}]}]}
        else:
            assert command == 'test-details' and args[7:] == ['--test-id', identifier]
            data = {'testIdentifier': identifier, 'testResult': outcome, 'testRuns': [{'children': [
                {'nodeType': 'Failure Message', 'name': '/private/secret/AssociatedLifecycle.swift:333: XCTAssertEqual failed - synthetic-value',
                 'children': [{'nodeType': 'Source Code Reference', 'name': 'AssociatedUIContract.swift:52'},
                              {'nodeType': 'Source Code Reference', 'name': 'Private.swift:7'},
                              {'nodeType': 'Attachment', 'name': 'AssociatedLifecycle.swift:999'}]}]}]}
        return CompletedProcess(args, 0, json.dumps(data), 'synthetic-secret')
    monkeypatch.setattr(harness.subprocess, 'run', fake)
    harness.report_parent_failure('error: Failed to get snapshot synthetic-cookie', bundle, method)
    result = outcome.lower() if outcome in ('Passed', 'Failed') else 'unknown'
    assert capsys.readouterr().out.splitlines() == [
        'Q2 parent xcresult: summary=readable', 'Q2 parent xcresult: tests=readable',
        'Q2 parent xcresult: test=found result='+result, 'Q2 parent xcresult: details=readable',
        'Q2 parent xcresult: result='+result+' incidents=1',
        'Q2 parent xcresult: location=AssociatedLifecycle.swift:333',
        'Q2 parent xcresult: location=AssociatedUIContract.swift:52',
        'Q2 parent failure: draft-persisted', 'Q2 parent failure: snapshot-unavailable']
    assert calls == ['summary', 'tests', 'test-details']


@pytest.mark.parametrize('fault,status', [('timeout','timeout'), ('absent-tool','tool-unavailable'),
    ('command-failed','command-failed'), ('bad-json','invalid'), ('wrong-schema','invalid')])
def test_parent_failure_summary_unavailable_is_safe(tmp_path, monkeypatch, capsys, fault, status):
    def fake(args, **kw):
        if fault == 'timeout':
            raise TimeoutExpired(args, 30, output='synthetic-secret')
        if fault == 'absent-tool':
            raise FileNotFoundError('synthetic-secret')
        return CompletedProcess(args, int(fault == 'command-failed'),
            'synthetic-secret' if fault == 'bad-json' else '{"private":"synthetic-secret"}', 'synthetic-secret')
    monkeypatch.setattr(harness.subprocess, 'run', fake)
    harness.report_parent_failure('error: synthetic-secret', tmp_path/'parent.xcresult', 'testParentLifecycle')
    assert capsys.readouterr().out.splitlines() == [
        'Q2 parent xcresult: summary='+status, 'Q2 parent xcresult: tests='+status,
        'Q2 parent xcresult: test=absent', 'Q2 parent failure: unclassified']


@pytest.mark.parametrize('fault', ['absent','ambiguous','invalid-details'])
def test_parent_failure_exact_case_and_malformed_details(tmp_path, monkeypatch, capsys, fault):
    identifier = 'AssociatedLifecycle/testParentLifecycle()'
    node = {'nodeType': 'Test Case', 'nodeIdentifier': identifier, 'result': 'Passed'}
    def fake(args, **kw):
        command = args[4]
        if command == 'summary':
            data = {'testFailures': []}
        elif command == 'tests':
            data = {'testNodes': [node, node] if fault == 'ambiguous' else [] if fault == 'absent' else [node]}
        else:
            assert fault == 'invalid-details'
            data = {'testIdentifier': ['synthetic-secret'], 'testRuns': []}
        return CompletedProcess(args, 0, json.dumps(data), '')
    monkeypatch.setattr(harness.subprocess, 'run', fake)
    harness.report_parent_failure('', tmp_path/'parent.xcresult', 'testParentLifecycle')
    output = capsys.readouterr().out
    assert 'synthetic-secret' not in output
    assert ('details=invalid' if fault == 'invalid-details' else 'test='+fault) in output


@pytest.mark.parametrize('fault', ['none', 'relocated-container', 'failed-runner', 'missing-receipt', 'failed-controller', 'changed-profile-before', 'changed-profile-after', 'changed-generation', 'unfinished'])
def test_parent_legs_preserve_profile_and_require_every_receipt(tmp_path, monkeypatch, fault):
    class State:
        lock = threading.Lock()
        next = 0
        failed = False
        @property
        def finished(self):
            return self.next == 7 and not self.failed and fault != 'unfinished'
    state = State()
    calls, checks = [], []
    device = '12345678-1234-1234-1234-123456789abc'
    configured = tmp_path/'parent.xctestrun'
    def fake(args, **kw):
        index = len(calls)
        method, before, after = harness.PARENT_LEGS[index]
        assert state.next == before
        assert args == ['xcodebuild', 'test-without-building', '-xctestrun', str(configured),
            '-destination', 'platform=iOS Simulator,id='+device, '-parallel-testing-enabled', 'NO',
            '-only-testing:'+harness.TARGET+'/AssociatedLifecycle/'+method,
            '-resultBundlePath', str(tmp_path/(method+'.xcresult'))]
        assert kw['timeout'] == 300
        calls.append(method)
        state.next = before if index == 1 and fault == 'missing-receipt' else after
        state.failed = index == 1 and fault == 'failed-controller'
        return CompletedProcess(args, 1 if index == 1 and fault == 'failed-runner' else 0, '')
    def verify():
        checks.append(True)
        changed = ((fault == 'changed-profile-before' and len(checks) == 2) or
                   (fault == 'changed-profile-after' and len(checks) == 3))
        relocated = fault == 'relocated-container' and len(checks) >= 3
        regenerated = fault == 'changed-generation' and len(checks) == 3
        return ('relocated-container' if relocated else 'same-container',
                'different-profile' if changed else 'same-profile',
                'different-generation' if regenerated else 'same-generation')
    monkeypatch.setattr(harness.subprocess, 'run', fake)
    monkeypatch.setattr(harness, 'report_parent_failure', lambda *args: None)
    monkeypatch.setattr(harness, 'report_native_startup', lambda *args: None)
    if fault in ('none', 'relocated-container'):
        harness.run_parent_legs(configured, device, tmp_path, state, verify)
        assert len(calls) == 4 and len(checks) == 7
    else:
        with pytest.raises(RuntimeError, match='iOS parent'):
            harness.run_parent_legs(configured, device, tmp_path, state, verify)
        assert len(calls) == (1 if fault == 'changed-profile-before' else 4 if fault == 'unfinished' else 2)


@pytest.mark.parametrize('fault', ['first-runner','controller-failed','missing-204','timeout','passed-test-failed-runner'])
def test_parent_first_leg_failure_preserves_structural_evidence(tmp_path, monkeypatch, capsys, fault):
    class State:
        lock = threading.Lock()
        next = 0
        failed = False
        finished = False
    state = State()
    calls = []
    def fake(args, **kw):
        assert not calls
        assert '-only-testing:'+harness.TARGET+'/AssociatedLifecycle/testParentLifecycle' in args
        calls.append(True)
        state.next = 3
        state.failed = fault == 'controller-failed'
        output = 'Q2 parent UI: stopStateVerified\nsynthetic-secret\n'
        if fault == 'missing-204':
            output += 'Q2 parent checkpoint: parentPersist urlError=-1005\n'
        else:
            output += 'Q2 parent checkpoint: parentPersist status=204\nQ2 parent UI: persistHTTP204Verified\n'
        if fault == 'timeout':
            raise TimeoutExpired(args, 300, output=output.encode())
        return CompletedProcess(args, 0 if state.failed else 65, output)
    def report(output, bundle, method):
        assert method == 'testParentLifecycle'
        if fault == 'passed-test-failed-runner':
            print('Q2 parent xcresult: result=passed incidents=0')
    def verify():
        pytest.fail('Profile check or continuation reached despite failed first leg')
    monkeypatch.setattr(harness.subprocess, 'run', fake)
    monkeypatch.setattr(harness, 'report_parent_failure', report)
    monkeypatch.setattr(harness, 'report_native_startup', lambda *args: None)
    with pytest.raises(TimeoutExpired if fault == 'timeout' else RuntimeError):
        harness.run_parent_legs(tmp_path/'parent.xctestrun', 'device', tmp_path, state, verify)
    output = capsys.readouterr().out
    runner = 'timeout' if fault == 'timeout' else '0' if state.failed else '65'
    assert f'Q2 parent leg: testParentLifecycle runner={runner} expected=3 actual=3 controllerFailed={int(state.failed)}' in output
    assert ('Q2 parent UI: persistHTTP204Verified' in output) == (fault != 'missing-204')
    assert ('urlError=-1005' in output) == (fault == 'missing-204')
    assert ('result=passed incidents=0' in output) == (fault == 'passed-test-failed-runner')
    assert 'synthetic-secret' not in output and len(calls) == 1


def test_parent_annotations_only_show_sanitized_evidence(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv('KOT_Q2_ANNOTATIONS', '1')
    monkeypatch.setattr(harness, 'xcresult_json', lambda *args: ('command-failed', None))
    harness.report_parent_failure('/private/path/AssociatedLifecycle.swift:493: error: Failed to get snapshot synthetic-secret', tmp_path, 'testParentLifecycle')
    output = capsys.readouterr().out
    notices = [line for line in output.splitlines() if line.startswith('::notice')]
    assert len(notices) == 1
    assert 'location=AssociatedLifecycle.swift:493' in notices[0]
    assert 'Q2 parent failure: snapshot-unavailable' in notices[0]
    assert '/private/' not in output
    assert 'synthetic-secret' not in output


def test_parent_fallback_uses_new_family_and_checks_child_unchanged(tmp_path, monkeypatch):
    xctestrun = tmp_path / 'fixture.xctestrun'
    xctestrun.touch()
    monkeypatch.setenv('RUNNER_TEMP', str(tmp_path))
    monkeypatch.setattr(harness, 'require_runner', lambda env, platform: None)
    calls = []

    class FreshFamily:
        def __init__(self, root):
            assert root.parent == tmp_path
            self.root = root
            calls.append('new')
        @contextmanager
        def online(self):
            calls.append('online')
            yield
            calls.append('offline')
        def prepare(self):
            calls.append('prepare')
        def completed(self):
            calls.append('unchanged')

    def parent(template, configured, root, family):
        assert template == 'synthetic-device' and configured == xctestrun.resolve()
        assert root == family.root
        calls.append('parent')

    monkeypatch.setattr(harness, 'Family', FreshFamily)
    monkeypatch.setattr(harness, 'run_parent', parent)
    harness.run_parent_only('synthetic-device', xctestrun)
    assert calls == ['new', 'online', 'prepare', 'offline', 'unchanged', 'parent', 'unchanged']
    assert list(tmp_path.iterdir()) == [xctestrun]


def test_parent_started_output_has_only_fixed_value(tmp_path, monkeypatch):
    output = tmp_path / 'step-output'
    monkeypatch.setenv('GITHUB_OUTPUT', str(output))
    harness.mark_parent_started()
    assert output.read_text(encoding='utf-8') == 'parent_started=true\n'
