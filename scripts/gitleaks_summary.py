"""Count redacted Gitleaks findings using fixed, public categories only.

This is diagnostic output, never a scanner exemption or a release decision.
Do not print report text, paths, line numbers, identifiers, or match values.
"""
from collections import Counter
import json
from pathlib import Path
import sys

MAX_REPORT = 16 * 1024 * 1024
GROUPS = {
    'source-registry': {'scripts/stage_vapid_source.py', 'scripts/ocr/model-notices.cjs'},
    'source-collectors': {'scripts/collect_debian_image_sources.sh', 'scripts/collect_ocr_sources.sh', 'scripts/debian_sources.py'},
    'source-archive': {'licenses/sources/py-vapid-1.9.6-upstream.tar.gz'},
    'notices': {'scripts/ocr/licenses/native/' + name + '.txt' for name in (
        'giflib', 'leptonica', 'libjpeg', 'libpng', 'libtiff', 'libwebp',
        'libwebp-patents', 'openlibm', 'tesseract', 'zlib', 'tr46')},
    'workflow': {'.github/workflows/rc-evidence.yml', '.github/workflows/security-audit.yml'},
    'packaging': {'packaging/rc1/accept_kit.sh', 'packaging/rc1/build_kit.sh', 'windows/installer_build.py'},
    'docs': {'CHANGELOG.md', 'THIRD-PARTY-NOTICES.md', 'docs/ASTRA-AUDIT-RC1-FINAL-GATE-RESOLUTION.md',
             'docs/DEVELOPMENT_STATUS.md', 'docs/FINAL-RC-COVERAGE.md', 'docs/INSTALL-RC1.md',
             'docs/INSTALL-WINDOWS.md', 'docs/LICENSE-AUDIT.md', 'docs/OCR-SOURCE-PROVENANCE.md',
             'docs/RC1-PRIORITY-TRACKER.md', 'docs/RELEASE-RC1.md', 'docs/ROADMAP.md'},
    'tests': {'tests/test_vapid_source.py', 'tests/ocr_model_provenance.cjs', 'tests/test_gitleaks_summary.py'},
}
RULES = {'generic-api-key', 'private-key'}


def summarize(report):
    with report.open('rb') as stream:
        raw = stream.read(MAX_REPORT + 1)
    if len(raw) > MAX_REPORT:
        raise ValueError('oversized report')
    rows = json.loads(raw)
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ValueError('invalid report')
    counts = Counter()
    for row in rows:
        path = row.get('File')
        path = path.removeprefix('./') if isinstance(path, str) else ''
        group = next((name for name, paths in GROUPS.items() if path in paths), 'other')
        rule = row.get('RuleID')
        rule = rule if isinstance(rule, str) and rule in RULES else 'other'
        counts[group, rule] += 1
    return counts


def main(args):
    if len(args) != 2:
        return 2
    for label, filename in zip(('history', 'tree'), args):
        try:
            counts = summarize(Path(filename))
        except (OSError, ValueError, RecursionError):
            print(f'Gitleaks aggregate {label} unavailable')
            continue
        print(f'Gitleaks aggregate {label} total={sum(counts.values())}')
        for (group, rule), count in sorted(counts.items()):
            print(f'Gitleaks aggregate {label} {group}/{rule}={count}')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
