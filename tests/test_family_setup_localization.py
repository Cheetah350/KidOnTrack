"""Language contracts for family setup and the optional day presentations."""
import json
from pathlib import Path

LOCALES = Path(__file__).resolve().parents[1] / "kidontrack" / "static" / "locales"
AGE_BANDS = ("5–7", "8–11", "12–15", "16–18")
DAY_STAGES = ("daily_now", "daily_upcoming", "daily_finished")
PERIODS = ("routine_morning", "routine_after_school", "routine_evening")
STEPS = ("children", "homes", "school", "routines", "tasks", "devices", "week")
ACTIONS = ("resume", "skip", "finish", "previous", "next", "close")


def labels(code):
    return json.loads((LOCALES / f"{code}.json").read_text(encoding="utf-8"))


def test_family_setup_language_contract():
    english = labels("en")
    copy = ("family_start", "family_welcome", "family_intro", "display_profile",
            "display_help", "display_default", "setup_done", "setup_optional",
            "stay_first", "stay_arrival", "stay_departure", "stay_other",
            "stay_weekly","stay_last","stay_range","stay_next","stay_hint","school_auto",
            "school_follow","school_unavailable","supplies","school_included", "school_other", "school_online", "timetable_alternate",
            "nav_more", "nav_less", "pack_my_bag", "bag_offline_days", *DAY_STAGES, *PERIODS,
            *("setup_" + key for key in (*STEPS, *ACTIONS)))
    for row in labels("manifest")["languages"]:
        code = row["code"]
        text = labels(code)
        for key in copy:
            assert text[key].strip() and text[key] != key, (code, key)
        assert "KidOnTrack" in text["family_welcome"], code
        assert "QR" in text["setup_devices"], code
        for group in (STEPS, ACTIONS, ("done", "optional")):
            assert len({text["setup_" + key] for key in group}) == len(group), (code, group)
        assert len({text[key] for key in DAY_STAGES}) == len(DAY_STAGES), code
        assert len({text[key] for key in PERIODS}) == len(PERIODS), code
        assert text["nav_more"] != text["nav_less"], code
        if code != "en":
            for key in ("family_intro", "display_help", *("setup_" + step for step in STEPS)):
                assert text[key] != english[key], (code, key)


def test_age_band_labels_are_distinct_and_match_their_values():
    for row in labels("manifest")["languages"]:
        code = row["code"]
        text = labels(code)
        names = {text["display_default"]}
        for band in AGE_BANDS:
            key = "display_" + band.replace("–", "_")
            age, separator, name = text[key].partition(" · ")
            assert band in age and separator and name.strip(), (code, key)
            names.add(name)
        assert len(names) == 1 + len(AGE_BANDS), code
