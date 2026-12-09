#!/usr/bin/env bash
# Run only inside an isolated clone; never uploads evidence or alters refs.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
command -v gitleaks >/dev/null || { echo "Install the official Gitleaks CLI first." >&2; exit 127; }
report="$(mktemp -d)"
chmod 700 "$report"
printf 'Local audit reports: %s\n' "$report"
gitleaks version
status=0
gitleaks git --config .gitleaks.toml --log-opts="--all --full-history" --redact=100 --report-format json --report-path "$report/history.json" . || status=$?
tree_status=0
gitleaks dir --config .gitleaks.toml --redact=100 --report-format json --report-path "$report/tree.json" . || tree_status=$?
printf 'History exit: %s; working tree exit: %s\n' "$status" "$tree_status"
if [ "$status" -ne 0 ] || [ "$tree_status" -ne 0 ]; then
  # Only aggregate fixed public categories; reports remain private and the gate stays failed.
  python3 scripts/gitleaks_summary.py "$report/history.json" "$report/tree.json" || true
  echo "Publication blocked: review redacted reports locally."
  exit 1
fi
echo "Gitleaks checks passed. Still review binary assets, PRs, logs, emails and license compliance."
