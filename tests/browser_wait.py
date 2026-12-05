"""Bounded browser-test polling without in-page dynamic eval.

Playwright wait_for_function can evaluate a string again inside the page.
A verified offline document has a strict CSP. Poll using direct CDP-backed
Page.evaluate calls instead; do not enable bypass_csp or unsafe-eval.
Only trusted, test-owned predicates may be passed here.
"""
import time


def wait_for_predicate(page, predicate, *, timeout_ms=30000):
    deadline = time.monotonic() + timeout_ms / 1000
    while True:
        if page.evaluate(predicate):
            return
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise AssertionError(f'Browser predicate timed out: {predicate}')
        page.wait_for_timeout(min(100, remaining * 1000))
