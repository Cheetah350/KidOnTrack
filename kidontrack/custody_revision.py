"""Optimistic custody revision token; legacy history remains authoritative."""
import hashlib
import json


def snapshot(c, rule_id):
    row = c.execute(
        'SELECT id,child_id,home_id,data FROM custody WHERE id=?',
        (rule_id,),
    ).fetchone()
    if row is None:
        return None
    # A previous edit/delete changes the history ID even if the data later
    # returns to the same value or SQLite reuses an identifier.
    last = c.execute(
        "SELECT COALESCE(MAX(id),0) FROM history_log WHERE entity='custody' AND entity_id=?",
        (rule_id,),
    ).fetchone()[0]
    payload = json.dumps([*tuple(row), last], ensure_ascii=True, separators=(',', ':'))
    return {'rule': json.loads(row[3]), 'revision': hashlib.sha256(payload.encode('ascii')).hexdigest()}
