"""Contracts of the browser qualification helpers, not a WebKit emulator."""
from copy import deepcopy
from types import SimpleNamespace

import pytest

from tests import browser_release as release


def test_locale_change_reloads_exactly_once_and_waits_for_both_documents(monkeypatch):
    calls = []
    page = SimpleNamespace(
        locator=lambda selector: SimpleNamespace(get_attribute=lambda name: 'fr' if len(calls) < 3 else 'nl'),
        reload=lambda: (calls.append(('reload',)) or SimpleNamespace(status=200)),
    )
    monkeypatch.setattr(release, 'settled_dashboard',
                        lambda p, locale, child: calls.append(('settled', locale, child)))
    monkeypatch.setattr(release, 'api', lambda p, method, path, body: calls.append((method, path, body)))
    release.reload_preference(page, 'nl', child=True)
    assert calls == [('settled', release.catalog('fr'), True),
                     ('PUT', '/api/preferences', {'language': 'nl'}), ('reload',),
                     ('settled', release.catalog('nl'), True)]


def test_failed_navigation_is_not_retried_or_accepted(monkeypatch):
    calls = []
    page = SimpleNamespace(locator=lambda selector: SimpleNamespace(get_attribute=lambda name: 'fr'),
                           reload=lambda: (calls.append('reload') or SimpleNamespace(status=503)))
    monkeypatch.setattr(release, 'settled_dashboard', lambda *args: calls.append('settled'))
    monkeypatch.setattr(release, 'api', lambda *args: calls.append('preference'))
    with pytest.raises(AssertionError):
        release.reload_preference(page, 'en')
    assert calls == ['settled', 'preference', 'reload']


@pytest.mark.parametrize('lang', ['fr', 'en'])
def test_shell_json_attestation_uses_candidate_manifest(lang):
    manifest, _ = release.bundle()
    observed = []

    def evaluate(script, entries=None):
        if entries is not None:
            observed.extend(entries)
            assert 'crypto.subtle.digest' in script and 'response.arrayBuffer()' in script
            return deepcopy(entries)
        if script.startswith('catalog.tasks'):
            return True
        return release.catalog(lang)['Connexion']

    release.attest_shell_json(SimpleNamespace(evaluate=evaluate), lang)
    expected = [entry for entry in manifest['assets'] if entry['url'] in {
        '/static/locales/manifest.json', '/static/locales/en.json', f'/static/locales/{lang}.json'
    } or entry['url'].startswith('/static/catalog.json?')]
    assert observed == expected and len(observed) == (3 if lang == 'en' else 4)


def test_shell_json_attestation_rejects_hash_mismatch():
    def evaluate(script, entries):
        changed = deepcopy(entries)
        changed[0]['sha256'] = '0' * 64
        return changed

    with pytest.raises(AssertionError, match='differs from the candidate manifest'):
        release.attest_shell_json(SimpleNamespace(evaluate=evaluate), 'fr')
