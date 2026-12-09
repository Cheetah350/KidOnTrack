import json
from pathlib import Path
import runpy

M = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'scripts/gitleaks_summary.py'))


def test_aggregate_never_outputs_report_fields(tmp_path, capsys):
    marker = 'sensitive' + '-fixture'
    report = tmp_path / 'fixture.json'
    report.write_text(json.dumps([
        {'File': './scripts/stage_vapid_source.py', 'RuleID': 'generic-api-key', 'Secret': marker},
        {'File': 'unrecognized/location', 'RuleID': 'unrecognized-rule', 'Match': marker},
        {'File': 'scripts/ocr/licenses/native/zlib.txt', 'RuleID': 'private-key', 'Commit': marker},
        {'File': {'unexpected': marker}, 'RuleID': []},
    ]))
    assert M['main']([str(report), str(tmp_path / 'missing')]) == 0
    assert capsys.readouterr().out.splitlines() == [
        'Gitleaks aggregate history total=4',
        'Gitleaks aggregate history notices/private-key=1',
        'Gitleaks aggregate history other/other=2',
        'Gitleaks aggregate history source-registry/generic-api-key=1',
        'Gitleaks aggregate tree unavailable',
    ]


def test_invalid_reports_are_unavailable(tmp_path, capsys):
    invalid = tmp_path / 'invalid.json'
    invalid.write_text('{"fixture":"do not print"}')
    assert M['main']([str(invalid), str(invalid)]) == 0
    assert capsys.readouterr().out.splitlines() == [
        'Gitleaks aggregate history unavailable', 'Gitleaks aggregate tree unavailable']
