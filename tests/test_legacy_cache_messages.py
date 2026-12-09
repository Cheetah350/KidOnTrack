"""Read-only recovery must not promise a writable or fixed 24-hour snapshot."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / 'kidontrack/static'
KEYS = ('offline_warning', 'offline_tasks_readonly')
PRIMARY = {
    'en': ('Older local copy. Revocation can only be checked after reconnecting.',
           'These tasks are read-only. Reconnect to make changes.'),
    'fr': ('Ancienne copie locale. La révocation ne peut être vérifiée qu’à la reconnexion.',
           'Ces tâches sont en lecture seule. Reconnecte-toi pour les modifier.'),
    'nl': ('Oudere lokale kopie. Intrekking kan pas na opnieuw verbinden worden gecontroleerd.',
           'Deze taken zijn alleen-lezen. Maak opnieuw verbinding om ze te wijzigen.'),
    'de': ('Ältere lokale Kopie. Ein Widerruf kann erst nach erneuter Verbindung geprüft werden.',
           'Diese Aufgaben sind schreibgeschützt. Stelle die Verbindung wieder her, um sie zu ändern.'),
}


def test_legacy_recovery_notice_and_explicit_safe_fallback():
    locales = ROOT / 'locales'
    manifest = json.loads((locales / 'manifest.json').read_text(encoding='utf-8'))
    assert len(manifest['languages']) == 34
    for row in manifest['languages']:
        code = row['code']
        data = json.loads((locales / (code + '.json')).read_text(encoding='utf-8'))
        assert tuple(data[key] for key in KEYS) == PRIMARY.get(code, PRIMARY['en']), code
    # These messages are used only by the legacy read-only view, not by the
    # current rolling offline window. Keep the existing disabled controls.
    legacy = (ROOT / 'extended.js').read_text(encoding='utf-8').split('function offlineView(){', 1)[1].split('let legacySyncing', 1)[0]
    assert 'if(offlineWindowView())return;' in legacy
    assert "F('offline_warning')" in legacy and "F('offline_tasks_readonly')" in legacy
    assert 'data-off="${item.id}"' in legacy and 'disabled>' in legacy
