#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
python -m pip check
python -m pytest -q tests
node --check kidontrack/static/weather.js
node --check kidontrack/static/app.js
node --check kidontrack/static/setup-guide.js
node --check kidontrack/static/installation.js
node --check kidontrack/static/offline-window.js
node --check kidontrack/static/admin-connection.js
node --check kidontrack/static/offline-parent.js
node --check kidontrack/static/planner.js
node --check kidontrack/static/sw.js
node --check kidontrack/static/extended.js
node --check kidontrack/static/timetable.js
node --check kidontrack/static/family_experience.js
node --check kidontrack/static/calendar_sync.js
node --check kidontrack/static/calendar-oauth.js
node --check kidontrack/static/manual_holidays.js
python -m py_compile scripts/generate_locale_drafts.py scripts/apply_locale_drafts.py scripts/export_web_shell.py scripts/prepare_ocr_pack.py
node tests/timetable_geometry.cjs
node tests/offline_queue_contracts.cjs
node tests/api_session_guard.cjs
node tests/revoked_profile_contracts.cjs
node tests/secondary_revocation_contracts.cjs
node tests/backup_session_contracts.cjs
node tests/direct_backup_contracts.cjs
node tests/native_backup_chunks.cjs
node tests/native_transport_contracts.cjs
node tests/profile_migration_contracts.cjs
node tests/ios_profile_migration_contracts.cjs
node tests/offline_structured.cjs
node tests/shell_inventory_contracts.cjs
node tests/web_shell.cjs
node tests/web_shell_bounds.cjs
node tests/family_calendar.cjs
node tests/custody_editor.cjs
node tests/packing_templates.cjs
node tests/structured_packing.cjs
node tests/transfer_checklists.cjs
node tests/event_checklists.cjs
node tests/checklist_history.cjs
node tests/checklist_pagination.cjs
node tests/locale_runtime.cjs
node tests/ocr_model_provenance.cjs
bash -n scripts/vendor-ocr.sh
