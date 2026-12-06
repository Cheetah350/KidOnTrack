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
