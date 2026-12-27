"""Portable tests of the Android instrumentation result gate."""
import pytest
from check_android_instrumentation import verify

GOOD = 'INSTRUMENTATION_RESULT: stream=\nTime: 2.4\n\nOK (4 tests)\n\nINSTRUMENTATION_CODE: -1\n'


def test_exact_success():
    verify(GOOD, 4)


@pytest.mark.parametrize('output', ['', GOOD.replace('4 tests', '0 tests'), GOOD.replace('4 tests', '3 tests'),
                                    GOOD.replace('CODE: -1', 'CODE: 0'), GOOD + 'INSTRUMENTATION_FAILED\n',
                                    GOOD + 'FAILURES!!!\n', GOOD + 'INSTRUMENTATION_RESULT: shortMsg=Crash\n',
                                    GOOD + GOOD, GOOD.replace('INSTRUMENTATION_CODE: -1\n', '')])
def test_failure_or_incomplete_suite_is_red(output):
    with pytest.raises(RuntimeError):
        verify(output, 4)


def test_pretty_runner_output_seen_in_ci_is_not_proof_of_completion():
    pretty = ('org.kidontrack.app.NativeAuthResponseDeviceTest:..\n'
              'org.kidontrack.app.NativeSignedSetupDeviceTest:..\n\n'
              'Time: 13.351\n\nOK (4 tests)\n')
    with pytest.raises(RuntimeError):
        verify(pretty, 4)
    verify('INSTRUMENTATION_RESULT: stream=\n' + pretty + '\nINSTRUMENTATION_CODE: -1\n', 4)


def test_diagnostics_never_copy_instrumentation_messages():
    text = ('INSTRUMENTATION_STATUS: test=testFreshSignedSetup\n'
            'java.lang.NullPointerException: private-fixture\n'
            ' at org.kidontrack.app.MainActivity.configure(MainActivity.java:112)\n')
    with pytest.raises(RuntimeError) as error:
        verify(text, 4)
    assert 'testFreshSignedSetup' in str(error.value)
    assert 'MainActivity#112' in str(error.value)
    assert 'private-fixture' not in str(error.value)
