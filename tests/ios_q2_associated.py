"""Hosted iOS UI lifecycle, coordinated by an isolated synthetic HTTPS fixture.

Uses a newly-created simulator, not the existing Q1 profile or any real device.
"""
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import plistlib
import re
import secrets
import ssl
import subprocess
import sys
import tempfile
import threading
import time

import ios_simulator_smoke as smoke
import ios_signed_startup as signed
from ios_parent_identity import ParentProfileContinuity, require_same_parent_profile
from q2_desktop_fixture import Family
from q2_desktop_recovery import Recovery, checked

UUID = r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}'
PHASES = ('associated', 'offline', 'persist', 'recoverMarker', 'recoverCorrupt', 'recoverEvicted',
          'reconnect', 'replayed', 'undoOffline', 'persistUndo', 'revoke', 'revokedOffline', 'finished')
TARGET = 'KidOnTrackAssociatedUITests'


def require_runner(env, platform):
    if (platform != 'darwin' or env.get('GITHUB_ACTIONS') != 'true' or
            env.get('RUNNER_ENVIRONMENT') != 'github-hosted' or env.get('RUNNER_OS') != 'macOS' or
            not env.get('RUNNER_TEMP')):
        raise RuntimeError('Disposable hosted iOS simulator required')


def ui_labels(locales):
    """Use the approved dictionaries, not assumed pre-login English labels."""
    codes = [item['code'] for item in json.loads((locales / 'manifest.json').read_text(encoding='utf-8'))['languages']]
    if len(codes) != 34 or len(set(codes)) != 34 or not all(re.fullmatch('[a-z]{2}', code) for code in codes):
        raise ValueError('Unexpected active locale inventory')
    keys = ('Associer', 'offline_storage_error', 'Identifiant', 'Terminer', 'Annuler', 'pending_sync', 'Mot de passe')
    values = {key: set() for key in keys}
    for code in codes:
        dictionary = json.loads((locales / (code + '.json')).read_text(encoding='utf-8'))
        for key in keys:
            label = dictionary.get(key)
            if not isinstance(label, str) or not label.strip() or len(label) > 256:
                raise ValueError('Invalid localized UI test label')
            values[key].add(label)
    return {key: sorted(labels) for key, labels in values.items()}


UI_RECEIPT = re.compile(r'Q2 UI: (?:TLS preflight passed|exact invitation entered|connection submitted|WebView created|exact pairing form ready|associated dashboard ready|offline task ready|offline task queued|offline task persisted|marker recovery ready|corruption recovery ready|eviction recovery ready|reconnected dashboard ready|offline undo queued|offline undo persisted|revoked login ready|revoked offline login ready|diagnostic (?:setup=(?:true|false), connect=(?:true|false), web=(?:true|false), alerts=\d{1,5}|fields=\d{1,5}, exact=\d{1,5}, buttons=\d{1,5}, storageError=\d{1,5}, login=\d{1,5}, alerts=\d{1,5}|phase=(?:associate|offline|queue|persist|recoverMarker|recoverCorrupt|recoverEvicted|reconnect|undoOffline|undoQueue|persistUndo|revoked|revokedOffline), online=\d{1,5}, completed=\d{1,5}, offline=\d{1,5}, pending=\d{1,5}, title=\d{1,5}, other=\d{1,5}, login=\d{1,5}, native=(?:true|false), alerts=\d{1,5}))')


def ui_receipts(output):
    return [line.strip() for line in output.splitlines() if UI_RECEIPT.fullmatch(line.strip())]


PARENT_UI_RECEIPT = re.compile(r'(?:Q2 parent UI: (?:parent associated UI|parent offline read-only|parent draft absent after restart|parent reconnected editor|parent switched child|switched child offline|stopStateVerified|persistHTTP204Verified|cleanupEntered|cleanupAppFinished|cleanupFinished|step (?:offline|persist|reconnect|switched)\.(?:terminate|launch|dashboard|documentReady|planningVisible|dashboardReady|routines|newRoutine|editor|editorReady|verifyDraft|fieldLocate|fieldTap|fieldTapped|keyboardWait|keyboardReady|draftTyped|draftVerified|cancelTap|cancelTapped|editorClosed|logoutTap|logoutTapped|loginReady|pairOpenTapped|codeLocate|codeTapped|switchKeyboardWait|switchKeyboardReady|switchCodeTyped|switchCodeVerified|pairSubmitted|childReady))|Q2 UI: diagnostic phase=(?:offline|persist|reconnect|switched), bits=[01]{12}|Q2 UI: diagnostic phase=reconnect, switchBits=[01]{15}|Q2 parent checkpoint: (?:parentAssociated|parentOffline|parentPersist|parentReconnect|parentSwitched|switchedOffline|parentFinished) (?:status=[0-9]{1,3}|urlError=-?[0-9]{1,10}|otherError))')


def parent_ui_receipts(output):
    """Fixed stage receipts and structural bits only, never raw XCTest output."""
    return [line.strip() for line in output.splitlines() if PARENT_UI_RECEIPT.fullmatch(line.strip())]


# Classification is deliberately closed: the raw XCTest issue can include
# an entered invitation, a family name or an element's accessibility value.
# Emit fixed categories only, including framework failures that abort before
# waitFor can print its own diagnostic.
_PARENT_FAILURES = (
    ('editor-restored', 'Administrative editor unexpectedly restored'),
    ('planning-not-visible', 'Parent planning visible'),
    ('webview-not-ready', 'Parent WebView ready'),
    ('draft-persisted', 'Offline draft must not persist'),
    ('draft-replayed', 'Offline draft must not replay'),
    ('ambiguous-element', 'Multiple matching elements found'),
    ('snapshot-unavailable', 'Failed to get matching snapshot'),
    ('snapshot-unavailable', 'Failed to get snapshot'),
    ('application-not-running', 'Application is not running'),
    ('application-not-running', 'not running, cannot get snapshot'),
    ('idle-timeout', 'Timed out waiting for app to idle'),
    ('field-unavailable', 'Routine name available'),
    ('keyboard-not-ready', 'Routine editor keyboard ready'),
    ('draft-not-entered', 'Exact offline draft entered'),
    ('cancel-unavailable', 'Cancel the empty online editor'),
    ('editor-not-dismissed', 'Online editor dismissed'),
    ('logout-unavailable', 'Parent explicit logout'),
    ('login-not-restored', 'Logged out and private planning absent'),
    ('association-form-unavailable', 'Open child association form'),
    ('association-input-unavailable', 'Child association input'),
    ('association-keyboard-unavailable', 'Child association keyboard ready'),
    ('association-token-mismatch', 'Exact switched invitation entered'),
    ('association-submit-unavailable', 'Child association action'),
    ('child-switch-unverified', 'Other child only'),
    ('keyboard-focus', 'keyboard focus'),
    ('synthesize-event', 'Failed to synthesize event'),
    ('not-hittable', 'not hittable'),
    ('ui-quiescence', 'Failed to quiesce'),
    ('test-timeout', 'exceeded execution time allowance'),
    ('test-attachment', 'Failed to capture'),
    ('scrolled-element', 'Failed to scroll to visible'),
    ('automation-session', 'Lost connection to the automation session'),
    ('automation-interruption', 'Failed to perform AX action'),
    ('test-runner-interrupted', 'Early unexpected exit'),
    ('test-runner-interrupted', 'Test runner exited'),
    ('test-runner-interrupted', 'test runner failed'),
    ('app-crashed', 'app crashed'),
    ('app-crashed', 'crashed during'),
    ('snapshot-unavailable', 'Failed to obtain snapshot'),
    ('snapshot-unavailable', 'Error getting snapshot'),
    ('automation-interruption', 'Failed to perform action'),
    ('automation-interruption', 'Failed to get accessibility'),
)


def parent_failure_categories(output):
    # Only actual failure/issue lines, not ordinary XCTest action logs.
    candidates = [line for line in output.splitlines()
                  if re.search(r'error:|failed:|XCTAssert|failure|exception', line, re.I)]
    return sorted({category for category, needle in _PARENT_FAILURES
                   if any(needle.lower() in line.lower() for line in candidates)})


def xcresult_json(bundle, command, test_id=None):
    # No stdout/stderr or exception text from xcresulttool may reach CI.
    args = ['xcrun', 'xcresulttool', 'get', 'test-results', command, '--path', str(bundle)]
    if test_id is not None:
        args += ['--test-id', test_id]
    try:
        result = subprocess.run(args, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)
        if result.returncode:
            return 'command-failed', None
        data = json.loads(result.stdout)
        return ('readable', data) if isinstance(data, dict) else ('invalid', None)
    except FileNotFoundError:
        return 'tool-unavailable', None
    except subprocess.TimeoutExpired:
        return 'timeout', None
    except (OSError, ValueError, TypeError, RecursionError):
        return 'invalid', None


def test_nodes(roots):
    # Traverse only the schema's children, not arbitrary metadata/attachments.
    pending = list(roots) if isinstance(roots, list) else []
    while pending:
        node = pending.pop()
        if isinstance(node, dict):
            yield node
            children = node.get('children')
            if isinstance(children, list):
                pending.extend(children)


def parent_issue(receipt):
    # All callers construct receipts from closed enums, numeric fields or a
    # full-match UI receipt. Never pass an XCTest message or command line.
    print(receipt, flush=True)
    annotate_parent(receipt)


def annotate_parent(receipt):
    if os.environ.get('KOT_Q2_ANNOTATIONS') == '1':
        print('::notice title=iOS parent qualification::'+receipt, flush=True)


def report_parent_failure(output, bundle, method):
    if method not in {leg[0] for leg in PARENT_LEGS}:
        raise ValueError('Unexpected parent method')
    receipts = []
    def record(receipt):
        receipts.append(receipt)
        print(receipt, flush=True)

    locations = set()
    def collect_locations(message):
        for match in re.finditer(r'(?:^|[/(\s])(AssociatedLifecycle\.swift|AssociatedUIContract\.swift):([1-9][0-9]{0,4})(?=[:)\s]|$)', message):
            locations.add((match[1], int(match[2])))

    for line in output.splitlines():
        if 'error:' in line.lower() or ' failed' in line.lower():
            collect_locations(line)
    categories = set(parent_failure_categories(output))
    state, summary = xcresult_json(bundle, 'summary')
    failures = summary.get('testFailures') if summary else None
    if state == 'readable' and not isinstance(failures, list):
        state = 'invalid'
    record('Q2 parent xcresult: summary='+state)
    for issue in failures if isinstance(failures, list) else []:
        if isinstance(issue, dict) and isinstance(issue.get('failureText'), str):
            collect_locations(issue['failureText'])
            categories.update(parent_failure_categories('error: '+issue['failureText']))
    state, listing = xcresult_json(bundle, 'tests')
    roots = listing.get('testNodes') if listing else None
    if state == 'readable' and not isinstance(roots, list):
        state = 'invalid'
    record('Q2 parent xcresult: tests='+state)
    allowed_ids = {'AssociatedLifecycle/'+method, 'AssociatedLifecycle/'+method+'()'}
    matches = [node for node in test_nodes(roots) if node.get('nodeType') == 'Test Case'
               and isinstance(node.get('nodeIdentifier'), str) and node['nodeIdentifier'] in allowed_ids]
    if len(matches) != 1:
        record('Q2 parent xcresult: test='+('absent' if not matches else 'ambiguous'))
    else:
        node = matches[0]
        outcomes = {'Passed': 'passed', 'Failed': 'failed', 'Skipped': 'skipped', 'Expected Failure': 'expected-failure'}
        def outcome(value):
            return outcomes.get(value, 'unknown') if isinstance(value, str) else 'unknown'
        record('Q2 parent xcresult: test=found result='+outcome(node.get('result')))
        state, details = xcresult_json(bundle, 'test-details', node['nodeIdentifier'])
        runs = details.get('testRuns') if details else None
        if state == 'readable' and (not isinstance(runs, list) or not isinstance(details.get('testIdentifier'), str) or details['testIdentifier'] not in allowed_ids):
            state = 'invalid'
        record('Q2 parent xcresult: details='+state)
        if state == 'readable':
            incidents = [n for n in test_nodes(runs) if n.get('nodeType') == 'Failure Message']
            record('Q2 parent xcresult: result='+outcome(details.get('testResult'))+' incidents='+str(len(incidents)))
            # Only a known source basename and bounded numeric line. Never
            # emit source paths, free-form issue names or assertion values.
            for n in incidents:
                message = n.get('name')
                if isinstance(message, str):
                    categories.update(parent_failure_categories('error: '+message))
                for ref in [n, *test_nodes(n.get('children'))]:
                    if ref is not n and ref.get('nodeType') != 'Source Code Reference':
                        continue
                    value = ref.get('name')
                    if isinstance(value, str):
                        collect_locations(value)
    for file, line in sorted(locations):
        record(f'Q2 parent xcresult: location={file}:{line}')
    for category in sorted(categories) or ['unclassified']:
        record('Q2 parent failure: '+category)
    # Actions retains only ten notices per step. Keep the full structural
    # result and its source locations together even with many UI receipts.
    annotate_parent(' | '.join(receipts))


NATIVE_RECEIPT = re.compile(r'(?:vault-read -?\d{1,10}|transport-created|transport-init-failed|navigation-started|navigation-committed|navigation-finished|navigation-failed|document-served|transport-script-served|app-script-served|resource-rejected|resource-failed|bridge-rejected|storage-ready|(?:login|pairing|logout)-(?:bridge-admitted|storage-rejected|reservation-rejected|drain-started|drain-finished|request-started|vault-cleared|vault-set|fetch-failed)|auth-probe [01]{10}|auth-probe-unavailable|document-probe [01]{10}|dashboard-probe [01]{10}|parent-probe [01]{14}|parent-probe-unavailable|document-probe-unavailable)')


def native_receipts(output):
    """Allow only fixed simulator startup events, never raw unified logs."""
    records = json.loads(output)
    if not isinstance(records, list):
        raise ValueError('Unexpected simulator log format')
    result = []
    for record in records:
        if not isinstance(record, dict):
            continue
        event = record.get('eventMessage')
        if (record.get('subsystem') == 'org.kidontrack.app' and record.get('category') == 'signed-startup'
                and isinstance(event, str) and NATIVE_RECEIPT.fullmatch(event)):
            result.append(event)
    return result[-120:]


def report_native_startup(device):
    # The simulator is the dedicated disposable Q2 instance. Do not query
    # the host log, export xcresult, or dump raw URL/JS error strings.
    try:
        result = smoke.run('xcrun', 'simctl', 'spawn', device, 'log', 'show', '--last', '20m',
                           '--style', 'json', '--predicate',
                           'subsystem == "org.kidontrack.app" AND category == "signed-startup"', timeout=60)
        events = native_receipts(result.stdout)
    except (subprocess.SubprocessError, OSError, ValueError):
        print('Q2 native startup diagnostics unavailable', flush=True)
        return
    if not events:
        print('Q2 native startup diagnostics empty', flush=True)
    for event in events:
        print('Q2 native:', event, flush=True)


def configure_xctestrun(source, dest, values):
    """Edit only the standalone UI test runner environment, not the target app."""
    with source.open('rb') as stream:
        data = plistlib.load(stream)
    if 'TestConfigurations' in data:
        targets = [target for configuration in data['TestConfigurations'] for target in configuration['TestTargets']]
    else:
        targets = [target for key, target in data.items() if key != '__xctestrun_metadata__' and isinstance(target, dict)]
    candidates = [target for target in targets if target.get('TestBundlePath', '').endswith('/' + TARGET + '.xctest')]
    if len(candidates) != 1:
        raise RuntimeError('Expected exactly one associated UI test target')
    env = candidates[0].setdefault('EnvironmentVariables', {})
    if set(env) & set(values):
        raise RuntimeError('UI test environment collision')
    env.update(values)
    with dest.open('xb') as stream:
        plistlib.dump(data, stream)


@contextmanager
def simulator(template, identity):
    if not re.fullmatch(UUID, template.lower()):
        raise ValueError('Invalid template simulator identity')
    devices = json.loads(smoke.run('xcrun', 'simctl', 'list', 'devices', 'available', '-j', timeout=60).stdout)['devices']
    matches = [(runtime, d) for runtime, rows in devices.items() for d in rows if d['udid'] == template]
    if len(matches) != 1:
        raise RuntimeError('Template simulator unavailable')
    runtime, device = matches[0]
    kind = device['deviceTypeIdentifier']
    if not runtime.startswith('com.apple.CoreSimulator.SimRuntime.iOS-') or not kind.startswith('com.apple.CoreSimulator.SimDeviceType.iPhone-'):
        raise RuntimeError('Unexpected simulator runtime/type')
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes
    ca = x509.load_der_x509_certificate(Path(identity['trust']).read_bytes())
    if ca.fingerprint(hashes.SHA256()).hex() != identity['sha256']:
        raise RuntimeError('Fixture CA fingerprint mismatch')
    # Q1 has completed. Stop its simulator without deleting or modifying its
    # profile before booting the independent Q2 simulator.
    if device.get('state') == 'Booted':
        smoke.run('xcrun', 'simctl', 'shutdown', template, timeout=90)
    elif device.get('state') != 'Shutdown':
        raise RuntimeError('Template simulator not in a stable state')
    attempted = {template.lower()}
    for attempt in range(2):
        created = smoke.run('xcrun', 'simctl', 'create', 'KidOnTrack-Q2-disposable', kind, runtime, timeout=60).stdout.strip()
        if not re.fullmatch(UUID, created.lower()) or created.lower() in attempted:
            raise RuntimeError('Invalid newly created simulator identity')
        attempted.add(created.lower())
        try:
            smoke.run('xcrun', 'simctl', 'bootstatus', created, '-b', timeout=300)
            try:
                smoke.run('xcrun', 'simctl', 'keychain', created, 'add-root-cert', identity['trust'], timeout=180)
            except subprocess.TimeoutExpired:
                if attempt == 1:
                    raise
                # The timed-out mutation is ambiguous. Delete this disposable
                # simulator before trying once on a fresh instance; never
                # proceed with uncertain trust or reset the template keychain.
                print('Simulator root installation timed out; replacing disposable simulator once', flush=True)
                continue
            print('iOS fixture CA installed on dedicated simulator', flush=True)
            yield created
            return
        finally:
            try:
                smoke.run('xcrun', 'simctl', 'shutdown', created, timeout=90, check=False)
            finally:
                smoke.run('xcrun', 'simctl', 'delete', created, timeout=90)


class Controller:
    """Monotonic phase admission. A missing/failed transition cannot count as success."""
    phases = PHASES
    def __init__(self, family, recovery_factory=None):
        self.family = family
        self.recovery_factory = recovery_factory
        self.recovery = None
        self.next = 0
        self.listener = None
        self.device = None
        self.op = None
        self.lock = threading.Lock()
        self.failed = False

    def start(self):
        if self.listener is not None:
            raise RuntimeError('Family listener already started')
        listener = self.family.online()
        listener.__enter__()
        self.listener = listener

    def stop(self):
        if self.listener is None:
            raise RuntimeError('Family listener already stopped')
        listener, self.listener = self.listener, None
        listener.__exit__(None, None, None)
        self.family.offline()

    def close(self):
        if self.listener is not None:
            self.stop()

    def transition(self, name):
        with self.lock:
            if self.failed or self.next >= len(self.phases) or name != self.phases[self.next]:
                self.failed = True
                raise RuntimeError('Unexpected synthetic phase')
            try:
                self._transition(name)
            except BaseException:
                self.failed = True
                raise
            self.next += 1
            print('iOS associated phase:', name, 'passed', flush=True)

    def _transition(self, name):
        f = self.family
        if name == 'associated':
            deadline = time.monotonic() + 15
            while True:
                try:
                    self.device = f.associated_device()
                    break
                except AssertionError:
                    if time.monotonic() >= deadline:
                        raise
                    time.sleep(0.3)
            f.completed()
        elif name == 'offline':
            f.completed()
            self.stop()
        elif name == 'persist':
            f.offline()
            f.completed()
        elif name in ('recoverMarker', 'recoverCorrupt', 'recoverEvicted'):
            f.offline()
            f.completed()
            if self.recovery is None:
                self.recovery = self.recovery_factory()
            self.recovery.transition(name)
        elif name == 'reconnect':
            f.offline()
            f.completed()
            self.recovery.transition('verifyRecovery')
            self.start()
        elif name == 'replayed':
            self.op = f.completed(True)
            f.refresh_acknowledged(self.device)
        elif name == 'undoOffline':
            f.completed(True, self.op)
            self.stop()
        elif name == 'persistUndo':
            f.offline()
            f.completed(True, self.op)
        elif name == 'revoke':
            f.offline()
            f.completed(True, self.op)
            self.start()
            f.revoke(self.device)
            f.completed(True, self.op)
        elif name == 'revokedOffline':
            f.completed(True, self.op)
            self.stop()
        elif name == 'finished':
            f.offline()
            f.completed(True, self.op)
        else:
            raise RuntimeError('Unknown phase')

    @property
    def finished(self):
        return self.next == len(self.phases) and not self.failed and self.listener is None


class ParentController(Controller):
    """A separate, fresh simulator. Preserve the completed child campaign."""
    phases = ('parentAssociated', 'parentOffline', 'parentPersist', 'parentReconnect',
              'parentSwitched', 'switchedOffline', 'parentFinished')

    def __init__(self, family):
        from q2_parent_fixture import administrative_state
        super().__init__(family)
        self.unexpected = []
        self.baseline = administrative_state(family)
        self.parent = None
        self.switch = None

    def start(self):
        from q2_parent_fixture import parent_online
        if self.listener is not None:
            raise RuntimeError('Family listener already started')
        listener = parent_online(self.family, self.unexpected)
        listener.__enter__()
        self.listener = listener

    def ack(self, uid):
        from q2_parent_fixture import acknowledged
        deadline = time.monotonic() + 15
        while True:
            try:
                return acknowledged(self.family, uid)
            except AssertionError:
                if time.monotonic() >= deadline:
                    raise
                time.sleep(0.3)

    def _transition(self, name):
        from q2_parent_fixture import administrative_state
        f = self.family
        if name == 'parentAssociated':
            self.device = self.ack(self.parent['uid'])
        elif name == 'parentOffline':
            self.stop()
        elif name == 'parentPersist':
            f.offline()
        elif name == 'parentReconnect':
            self.start()
        elif name == 'parentSwitched':
            assert not any(d['device_id'] == self.device for d in f.api('GET', '/api/devices'))
            self.ack(self.switch['switch_uid'])
        elif name == 'switchedOffline':
            self.stop()
        elif name == 'parentFinished':
            f.offline()
            assert administrative_state(f) == self.baseline and not self.unexpected
        else:
            raise RuntimeError('Unknown parent phase')


@contextmanager
def control_server(controller, identity):
    nonce = secrets.token_urlsafe(24)
    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            self.request.settimeout(145)
            super().setup()
        def log_message(self, *args):
            pass
        def do_POST(self):
            if not secrets.compare_digest(self.headers.get('X-Kot-Phase', ''), nonce):
                status = 403
            elif self.headers.get('Content-Length', '0') != '0' or self.path[1:] not in controller.phases:
                status = 400
            else:
                try:
                    controller.transition(self.path[1:])
                    status = 204
                except Exception as error:
                    print('Synthetic iOS control failure:', self.path[1:], type(error).__name__, flush=True)
                    status = 500
            self.send_response(status)
            self.send_header('Content-Length', '0')
            self.end_headers()
    with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as http:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(identity['certificate'], identity['key'])
        http.socket = context.wrap_socket(http.socket, server_side=True)
        thread = threading.Thread(target=http.serve_forever, daemon=True)
        thread.start()
        try:
            yield f'https://127.0.0.1:{http.server_port}', nonce
        finally:
            http.shutdown()
            thread.join(10)
            if thread.is_alive():
                raise RuntimeError('Control server failed to stop')


def associated_data(device):
    data = smoke.installed_container(device, 'data')
    device_root = (Path.home() / 'Library/Developer/CoreSimulator/Devices' / device / 'data').resolve(strict=True)
    if not data.is_relative_to(device_root) or data == device_root:
        raise RuntimeError('Unexpected associated simulator data path')
    return data


def shell_recovery(device, built):
    data = associated_data(device)
    root = checked(data / 'Library/Application Support/NativeShell', data)
    if (root / 'profile-migration-v1').exists():
        raise ValueError('Unexpected pending profile migration')
    return Recovery(data, root / 'generations', built / 'kot-shell',
                    lambda: signed.marker(checked(root / 'profile-v1', data), signed.UUID))


# A new XCTest process for each critical relaunch, not a new app profile.
# Expected counts are cumulative and exact; a runner success cannot replace
# missing host receipts or a previously failed transition.
PARENT_LEGS = (
    ('testParentLifecycle', 0, 3),
    ('testParentPersist', 3, 4),
    ('testParentReconnect', 4, 6),
    ('testParentSwitchedOffline', 6, 7),
)


def run_parent_legs(configured, device, root, controller, verify_profile):
    identity = None
    for method, before, after in PARENT_LEGS:
        with controller.lock:
            if controller.failed or controller.next != before:
                raise RuntimeError('Unexpected iOS parent leg entry')
        if identity is not None:
            current = verify_profile()
            require_same_parent_profile(identity, current)
            identity = current
        bundle = root / (method + '.xcresult')
        print('iOS parent leg:', method, 'started', flush=True)
        try:
            result = subprocess.run(['xcodebuild', 'test-without-building', '-xctestrun', str(configured),
                '-destination', 'platform=iOS Simulator,id='+device, '-parallel-testing-enabled', 'NO',
                '-only-testing:'+TARGET+'/AssociatedLifecycle/'+method, '-resultBundlePath', str(bundle)],
                text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=300)
        except subprocess.TimeoutExpired as error:
            with controller.lock:
                actual_next, failed = controller.next, controller.failed
            parent_issue(f'Q2 parent leg: {method} runner=timeout expected={after} actual={actual_next} controllerFailed={int(failed)}')
            partial = error.output or ''
            if isinstance(partial, bytes):
                partial = partial.decode('utf-8', errors='replace')
            for line in parent_ui_receipts(partial):
                print(line, flush=True)
            report_parent_failure(partial, bundle, method)
            report_native_startup(device)
            # Do not let a command line or partial output escape via traceback.
            raise subprocess.TimeoutExpired('parent XCTest', 300) from None
        for line in parent_ui_receipts(result.stdout):
            print(line, flush=True)
        with controller.lock:
            actual_next, failed = controller.next, controller.failed
        print(f'Q2 parent leg: {method} runner={result.returncode} expected={after} actual={actual_next} controllerFailed={int(failed)}', flush=True)
        if result.returncode or failed or actual_next != after:
            receipts = parent_ui_receipts(result.stdout)
            parent_issue(f'Q2 parent leg: {method} runner={result.returncode} expected={after} actual={actual_next} controllerFailed={int(failed)}')
            if receipts:
                annotate_parent(' | '.join(receipts[-6:]))
            report_parent_failure(result.stdout, bundle, method)
            report_native_startup(device)
            raise RuntimeError('iOS parent lifecycle leg not fully executed: '+method)
        actual = verify_profile()
        if identity is not None:
            require_same_parent_profile(identity, actual)
        identity = actual
        print('iOS parent leg:', method, 'passed, same signed profile', flush=True)
    if not controller.finished:
        raise RuntimeError('iOS parent lifecycle not fully executed')


def run_parent(template, xctestrun, root, family):
    from q2_parent_fixture import parent_invite, switch_invite
    # Set only the synthetic parent locale, before the read-only observer.
    with family.online():
        assert family.api('PUT', '/api/preferences', {'language': 'en'})['ok']
    controller = ParentController(family)
    configured = xctestrun.with_name('kot-q2-parent.xctestrun')
    if configured.exists():
        raise RuntimeError('Unexpected prior parent UI configuration')
    try:
        with simulator(template, family.identity) as device, control_server(controller, family.identity) as (origin, nonce):
            controller.start()
            controller.parent = parent_invite(family)
            controller.switch = switch_invite(family)
            invitation = family.origin + '/#pair=' + controller.parent['token']
            configure_xctestrun(xctestrun, configured, {'KOT_Q2_INVITATION': invitation,
                'KOT_Q2_CONTROL': origin, 'KOT_Q2_NONCE': nonce,
                'KOT_Q2_SWITCH_TOKEN': controller.switch['switch_token'],
                'KOT_Q2_UI_LABELS': json.dumps(ui_labels(Path(__file__).resolve().parents[1] / 'kidontrack/static/locales'), ensure_ascii=False)})
            built = xctestrun.parent / 'Debug-iphonesimulator/KidOnTrack.app'
            with (built / 'Info.plist').open('rb') as stream:
                info = plistlib.load(stream)
            bundle = info['KotShellBundle']
            if info['CFBundleIdentifier'] != smoke.BUNDLE or not re.fullmatch('[a-f0-9]{64}', bundle):
                raise RuntimeError('Expected independently signed parent application')
            expected = signed.inventory(built / 'kot-shell')
            continuity = ParentProfileContinuity(bundle, expected)
            def verify_profile():
                return continuity.read(associated_data(device))
            run_parent_legs(configured, device, root, controller, verify_profile)
            print('iOS parent lifecycle: seven host receipts, read-only cold start, no administrative draft or replay, explicit logout and isolated child switch', flush=True)
    finally:
        configured.unlink(missing_ok=True)
        controller.close()


def validated_xctestrun(xctestrun):
    require_runner(os.environ, sys.platform)
    xctestrun = Path(xctestrun).resolve(strict=True)
    if not xctestrun.is_relative_to(Path(os.environ['RUNNER_TEMP']).resolve()):
        raise RuntimeError('UI test fixture outside runner temp')
    return xctestrun


def mark_parent_started():
    output = os.environ.get('GITHUB_OUTPUT')
    if output:
        with Path(output).open('a', encoding='utf-8') as stream:
            stream.write('parent_started=true\n')


def run_parent_only(template, xctestrun):
    # Fallback runs in a separate Python process and fresh synthetic family.
    # It cannot turn a failed child campaign green or inherit its partial DB.
    xctestrun = validated_xctestrun(xctestrun)
    with tempfile.TemporaryDirectory(prefix='kot-ios-q2-parent-', dir=os.environ['RUNNER_TEMP']) as scratch:
        root = Path(scratch)
        family = Family(root)
        with family.online():
            family.prepare()
        family.completed()
        run_parent(template, xctestrun, root, family)
        family.completed()


def run(template, xctestrun):
    xctestrun = validated_xctestrun(xctestrun)
    with tempfile.TemporaryDirectory(prefix='kot-ios-q2-', dir=os.environ['RUNNER_TEMP']) as scratch:
        root = Path(scratch)
        family = Family(root)
        controller = Controller(family)
        configured = xctestrun.with_name('kot-q2-associated.xctestrun')
        if configured.exists():
            raise RuntimeError('Unexpected prior UI test configuration')
        try:
            with simulator(template, family.identity) as device, control_server(controller, family.identity) as (origin, nonce):
                built = xctestrun.parent / 'Debug-iphonesimulator/KidOnTrack.app'
                controller.recovery_factory = lambda: shell_recovery(device, built)
                controller.start()
                fixture = family.prepare()
                invitation = fixture['origin'] + '/#pair=' + fixture['token']
                labels = ui_labels(Path(__file__).resolve().parents[1] / 'kidontrack/static/locales')
                configure_xctestrun(xctestrun, configured, {'KOT_Q2_INVITATION': invitation,
                    'KOT_Q2_CONTROL': origin, 'KOT_Q2_NONCE': nonce,
                    'KOT_Q2_UI_LABELS': json.dumps(labels, ensure_ascii=False)})
                # No parallel clone: only this newly created simulator trusts the ephemeral issuer.
                result = subprocess.run(['xcodebuild', 'test-without-building', '-xctestrun', str(configured),
                    '-destination', 'platform=iOS Simulator,id='+device, '-parallel-testing-enabled', 'NO',
                    '-only-testing:'+TARGET+'/AssociatedLifecycle/testLifecycle', '-resultBundlePath', str(root/'associated.xcresult')],
                    text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=1200)
                # Preserve fixed, value-free stage receipts even when the last
                # 60 XCTest lines are only repeated accessibility polling.
                for line in ui_receipts(result.stdout):
                    print(line, flush=True)
                if result.returncode or not controller.finished:
                    report_native_startup(device)
                    tail = '\n'.join(result.stdout.splitlines()[-60:]).replace(invitation, '[fixture invitation]').replace(fixture['token'], '[fixture token]').replace(nonce, '[fixture nonce]')
                    print(tail[-12000:], flush=True)
                    raise RuntimeError('iOS associated lifecycle not fully executed')
                with (built / 'Info.plist').open('rb') as stream:
                    info = plistlib.load(stream)
                bundle = info['KotShellBundle']
                if info['CFBundleIdentifier'] != smoke.BUNDLE or not re.fullmatch('[a-f0-9]{64}', bundle):
                    raise RuntimeError('Expected independently signed UI test application')
                data = associated_data(device)
                signed.state(data / 'Library/Application Support/NativeShell', bundle, signed.inventory(built / 'kot-shell'))
                print('iOS associated lifecycle: exact thirteen host receipts, UI test passed, three shell recoveries and pending undo revoked, verified shell and one server replay', flush=True)
            mark_parent_started()
            run_parent(template, xctestrun, root, family)
            family.completed(True, controller.op)
        finally:
            configured.unlink(missing_ok=True)
            controller.close()


if __name__ == '__main__':
    if len(sys.argv) == 3:
        run(sys.argv[1], sys.argv[2])
    elif len(sys.argv) == 4 and sys.argv[3] == '--parent-only':
        run_parent_only(sys.argv[1], sys.argv[2])
    else:
        raise SystemExit('Usage: ios_q2_associated.py TEMPLATE XCTESTRUN [--parent-only]')
