"""Embedded clients can silently ignore JS dialogs. Guard the whole shared UI."""
import re
from pathlib import Path


def test_dialogs_are_explicit_and_awaited():
    static = Path(__file__).resolve().parents[1] / 'kidontrack/static'
    sources = [*static.glob('*.js'), *static.glob('*.html')]
    browser_popup = re.compile(r'(?<![.\w])(?:alert|prompt|confirm)\s*\(|\b(?:window|globalThis|self)\s*\.\s*(?:confirm|alert|prompt|open)\s*\(')
    for path in sources:
        source = path.read_text(encoding='utf-8')
        assert not browser_popup.search(source), path.name
        # A forgotten await would authorize a write even after cancellation.
        for call in re.finditer(r'\b(?:confirmAction|confirmLocalClear)\s*\(', source):
            assert source[:call.start()].endswith(('function ', 'await ', 'return ')), path.name
