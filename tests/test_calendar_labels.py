"""Targeted RC1 weekday and reminder translation regressions (not linguistic certification)."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "kidontrack/static/locales"
WEEKDAYS = ("Lun", "Mar", "Mer", "Jeu", "Ven", "Sam", "Dim")


def test_weekday_abbreviations_and_relative_snooze():
    registry = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
    for entry in registry["languages"]:
        code = entry["code"]
        labels = json.loads((ROOT / f"{code}.json").read_text(encoding="utf-8"))
        days = [labels[key].strip() for key in WEEKDAYS]
        assert len(set(days)) == 7 and all(days), code
        assert labels["snooze_minutes"].count("{minutes}") == 1, code
        assert labels["departure"].strip() and labels["next_departure"].strip(), code


def test_known_calendar_and_snooze_mistranslations_do_not_return():
    expected = {
        "es": {"Mer": "Mié", "Ven": "Vie", "Sam": "Sáb", "Dim": "Dom"},
        "el": {"snooze_minutes": "Σε {minutes} λεπ."},
        "et": {"snooze_minutes": "{minutes} min pärast"},
        "fi": {"snooze_minutes": "{minutes} min kuluttua"},
        "it": {"departure": "Partenza", "snooze_minutes": "Tra {minutes} min"},
        "mk": {"departure": "Поаѓање"},
        "pt": {"snooze_minutes": "Daqui a {minutes} min"},
        "ru": {"snooze_minutes": "Через {minutes} мин"},
        "uk": {"snooze_minutes": "Через {minutes} хв"},
        "tr": {"snooze_minutes": "{minutes} dk sonra"},
    }
    for code, values in expected.items():
        labels = json.loads((ROOT / f"{code}.json").read_text(encoding="utf-8"))
        for key, value in values.items():
            assert labels[key] == value, (code, key)
