from tests.browser_wait import wait_for_predicate

import pytest


class FixturePage:
    def __init__(self, values):
        self.values = iter(values)
        self.calls = []
        self.delays = []

    def evaluate(self, predicate):
        self.calls.append(predicate)
        value = next(self.values)
        if isinstance(value, Exception):
            raise value
        return value

    def wait_for_timeout(self, ms):
        self.delays.append(ms)


def test_predicate_retained_and_polled():
    page = FixturePage([False, False, True])
    wait_for_predicate(page, 'OfflineWindow.get()?.queue.length === 1')
    assert page.calls == ['OfflineWindow.get()?.queue.length === 1'] * 3
    assert len(page.delays) == 2 and all(0 < delay <= 100 for delay in page.delays)


def test_false_predicate_is_not_accepted():
    page = FixturePage([False])
    with pytest.raises(AssertionError, match='Browser predicate timed out'):
        wait_for_predicate(page, 'false', timeout_ms=0)
    assert page.calls == ['false'] and not page.delays


def test_browser_errors_are_not_suppressed():
    page = FixturePage([RuntimeError('synthetic browser error')])
    with pytest.raises(RuntimeError, match='synthetic browser error'):
        wait_for_predicate(page, 'fixture')
    assert not page.delays
