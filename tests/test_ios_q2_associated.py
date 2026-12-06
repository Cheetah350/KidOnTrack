"""Portable iOS orchestration tests. No XCTest, Simulator or Keychain here."""
from contextlib import contextmanager
import json
from pathlib import Path
import plistlib
import ssl
from subprocess import CompletedProcess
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
    def revoke(self, device):
        assert self.live and self.done and device == 'synthetic-device'
        self.revoked = True


def test_controller_requires_all_ordered_receipts():
    f = FamilyDouble()
    c = harness.Controller(f)
    c.start()
    for phase in harness.PHASES:
        if phase == 'revoke':
            f.done = True
        c.transition(phase)
    assert c.finished and f.revoked and c.op == 'synthetic-operation'
    assert f.calls == ['start', 'stop', 'start', 'stop']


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
    c = harness.Controller(f)
    c.start()
    try:
        for phase in ('associated', 'offline', 'persist', 'reconnect'):
            c.transition(phase)
        with pytest.raises(AssertionError):
            c.transition('revoke')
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
            output = json.dumps({'devices': {runtime: [{'udid': template, 'deviceTypeIdentifier': kind}]}})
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
