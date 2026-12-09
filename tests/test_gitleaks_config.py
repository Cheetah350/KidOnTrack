"""Regression guard for the narrowly reviewed G01 scanner exception."""
from pathlib import Path
import re
import tomllib

ROOT = Path(__file__).resolve().parents[1]


def test_g01_gitleaks_exception_is_exact():
    config = tomllib.loads((ROOT / ".gitleaks.toml").read_text(encoding="utf-8"))
    assert config["extend"]["useDefault"] is True
    entries = [
        item for item in config["allowlists"]
        if item.get("description") == "G01 synthetic sibling packing operation identifier"
    ]
    assert len(entries) == 1
    entry = entries[0]
    assert set(entry) == {"description", "condition", "targetRules", "regexTarget", "regexes", "paths"}
    assert entry["condition"] == "AND"
    assert entry["targetRules"] == ["generic-api-key"]
    assert entry["regexTarget"] == "line"
    assert len(entry["regexes"]) == len(entry["paths"]) == 1
    line_rule = re.compile(entry["regexes"][0])
    path_rule = re.compile(entry["paths"][0])
    path = "tests/test_astra_final.py"
    source = (ROOT / path).read_text(encoding="utf-8")
    lines = [line for line in source.splitlines() if "g01-sibling-applied" in line]
    assert len(lines) == 1
    line = lines[0]
    assert line_rule.fullmatch(line)
    assert path_rule.fullmatch(path)
    assert path_rule.fullmatch("./" + path)
    assert not path_rule.fullmatch("other/" + path)
    assert not path_rule.fullmatch("tests/test_offline_window.py")
    assert not line_rule.fullmatch(line.replace("g01-sibling-applied", "different-operation-001"))
    assert not line_rule.fullmatch(line + " # unrelated content")
    assert not line_rule.fullmatch("other_call()")
