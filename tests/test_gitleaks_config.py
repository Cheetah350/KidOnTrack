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


def test_public_wheel_digest_exception_is_exact():
    config = tomllib.loads((ROOT / ".gitleaks.toml").read_text(encoding="utf-8"))
    assert config["extend"]["useDefault"] is True
    entries = [item for item in config["allowlists"]
               if item.get("description") == "Reviewed public py-vapid wheel SHA256"]
    assert len(entries) == 1
    entry = entries[0]
    assert set(entry) == {"description", "condition", "targetRules", "regexTarget", "regexes", "paths"}
    assert entry["condition"] == "AND"
    assert entry["targetRules"] == ["generic-api-key"]
    assert entry["regexTarget"] == "secret"
    assert len(entry["regexes"]) == len(entry["paths"]) == 1
    path = "scripts/verify_mpl_runtime.py"
    source = (ROOT / path).read_text(encoding="utf-8")
    public_digest = re.search(r"^VAPID_SHA = '([0-9a-f]{64})'$", source, re.M).group(1)
    assert public_digest == "06d775951016f63f0d0d6dd8babd333fc2f831f0769fd5db2e1ec8cfbbccc70f"
    value_rule, path_rule = re.compile(entry["regexes"][0]), re.compile(entry["paths"][0])
    assert value_rule.fullmatch(public_digest)
    assert not value_rule.fullmatch(public_digest[:-1] + "0")
    assert not value_rule.fullmatch(public_digest + "x")
    assert path_rule.fullmatch(path) and path_rule.fullmatch("./" + path)
    assert not path_rule.fullmatch("other/" + path)
    assert not path_rule.fullmatch("kidontrack/reminders.py")


def test_public_upstream_test_source_blob_exception_is_exact():
    import runpy
    import tarfile

    config = tomllib.loads((ROOT / '.gitleaks.toml').read_text(encoding='utf-8'))
    assert config['extend']['useDefault'] is True
    entries = [item for item in config['allowlists']
               if item.get('description') == 'Reviewed public py-vapid upstream test source Git blob']
    assert len(entries) == 1
    entry = entries[0]
    assert set(entry) == {'description', 'condition', 'targetRules', 'regexTarget', 'regexes', 'paths'}
    assert entry['condition'] == 'AND'
    assert entry['targetRules'] == ['generic-api-key']
    assert entry['regexTarget'] == 'line'
    assert len(entry['regexes']) == len(entry['paths']) == 1
    line_rule, path_rule = re.compile(entry['regexes'][0]), re.compile(entry['paths'][0])
    path = 'scripts/stage_vapid_source.py'
    member = 'py_vapid/tests/test_vapid.py'
    registry = runpy.run_path(str(ROOT / path))
    identity = registry['FILES'][member]
    lines = [line for line in (ROOT / path).read_text(encoding='utf-8').splitlines()
             if line.lstrip().startswith(repr(member) + ': ')]
    assert len(lines) == 1 and line_rule.fullmatch(lines[0])
    archive = ROOT / 'licenses/sources' / registry['ARCHIVE']
    registry['verify_archive'](archive)
    with tarfile.open(archive, 'r:gz') as source:
        with source.extractfile(registry['PREFIX'] + member) as stream:
            assert registry['blob'](stream.read()) == identity
    assert path_rule.fullmatch(path) and path_rule.fullmatch('./' + path)
    assert not path_rule.fullmatch('other/' + path)
    assert not path_rule.fullmatch('scripts/verify_mpl_runtime.py')
    assert not line_rule.fullmatch(lines[0].replace(identity, '0' * 40))
    assert not line_rule.fullmatch(lines[0].replace(member, 'other.py'))
    assert not line_rule.fullmatch(lines[0] + ' # unrelated content')


def test_display_profile_fixture_reviews_are_history_only():
    """Only the two original TestClient lines, never an entire path or future change."""
    entries = [line.strip() for line in (ROOT / '.gitleaksignore').read_text().splitlines()
               if line.strip() and not line.startswith('#')]
    commit = 'ada4f51bb6fdaadc82e0469a405ba8cca92a8b90'
    assert entries == [f'{commit}:tests/test_display_profile.py:generic-api-key:{n}' for n in (20, 28)]


def test_browser_fixture_review_is_scoped_to_disposable_credentials():
    config = tomllib.loads((ROOT / ".gitleaks.toml").read_text(encoding="utf-8"))
    entry, = [item for item in config["allowlists"]
              if item["description"] == "Reviewed synthetic child authentication fixture"]
    assert entry["targetRules"] == ["generic-api-key"]
    assert entry["condition"] == "AND" and entry["regexTarget"] == "secret"
    expression, = entry["regexes"]
    scope, = entry["paths"]
    assert expression == "^child-secret-123$"
    assert re.fullmatch(scope, "tests/browser_smoke.py")
    assert not re.fullmatch(scope, "tests/browser_release.py")
    assert not re.fullmatch(scope, "kidontrack/browser_smoke.py")
