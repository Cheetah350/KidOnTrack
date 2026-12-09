"""Explicit, revision-bound append of a packing draft to future one-off events."""
from datetime import timedelta
import hashlib
import json

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator

MAX_TARGETS = 20
MAX_CANDIDATES = 500


class Batch(BaseModel):
    model_config = ConfigDict(extra='forbid')
    event_ids: list[int] = Field(min_length=1, max_length=MAX_TARGETS)
    confirm: bool = False
    revision: str | None = Field(None, pattern=r'^[a-f0-9]{64}$')

    @model_validator(mode='after')
    def valid(self):
        if any(i <= 0 for i in self.event_ids) or len(set(self.event_ids)) != len(self.event_ids):
            raise ValueError('Invalid event selection')
        if self.confirm and self.revision is None:
            raise ValueError('Preview required')
        return self


def fail(message, code=409):
    raise HTTPException(code, message)


def merge_material(existing, draft):
    # Preserve the exact existing list, including any legacy duplicate entries.
    # The current packing/replay protocol still addresses exact item names.
    merged = list(existing)
    seen = set(existing)
    for item in draft:
        if item not in seen:
            merged.append(item)
            seen.add(item)
    if len(merged) > 80 or any(not item.strip() or len(item) > 100 for item in merged):
        fail('Vérifie les champs du formulaire.', 422)
    if len(', '.join(merged).encode('utf-16-le')) // 2 > 2000:
        fail('Vérifie les champs du formulaire.', 422)
    return merged


SELECT = """SELECT e.id,e.child_id,e.data,u.name AS child_name
    FROM events e JOIN users u ON u.id=e.child_id
    WHERE e.archived=0 AND u.active=1 AND u.role='child'
      AND json_extract(e.data,'$.repeat.frequency')='once'
      AND json_extract(e.data,'$.kind') NOT IN ('holiday','public_holiday')
      AND NOT EXISTS(SELECT 1 FROM event_overrides o WHERE o.event_id=e.id)
      AND (json_extract(e.data,'$.home_id') IS NULL OR EXISTS(
          SELECT 1 FROM homes h WHERE h.id=json_extract(e.data,'$.home_id')
          AND h.child_id=e.child_id AND h.archived=0))"""


def eligible(row, model, now, days=31):
    if row is None:
        return None
    event = model.model_validate_json(row['data'])
    if event.child_id != row['child_id'] or event.repeat.frequency != 'once' or not event.repeat.matches(event.repeat.start):
        return None
    bounds = event.bounds(event.repeat.start)
    if not bounds or not now < bounds[0] <= now + timedelta(days=days):
        return None
    return event, bounds[0]


def describe(row, event, start):
    return {'event_id': row['id'], 'child_id': row['child_id'], 'child_name': row['child_name'],
            'title': event.title, 'start': start.isoformat()}


def linked_visible(c,row,event):
    if getattr(event,'parent_stay_id',None) is None:return True
    from .event_occurrences import visible
    return visible(c,row['child_id'],row['id'],event.repeat.start) is not None


def targets(c, model, now, days):
    if not 1 <= days <= 31:
        fail('Vérifie les champs du formulaire.', 422)
    # Civil start date may be one day either side of the UTC date.
    first = (now - timedelta(days=1)).date().isoformat()
    last = (now + timedelta(days=days+1)).date().isoformat()
    rows = c.execute(SELECT + " AND json_extract(e.data,'$.repeat.start') BETWEEN ? AND ? ORDER BY e.id LIMIT ?",
                     (first, last, MAX_CANDIDATES+1)).fetchall()
    if len(rows) > MAX_CANDIDATES:
        fail('Too many occurrences; reduce range', 413)
    result = []
    for row in rows:
        current = eligible(row, model, now, days)
        if current and linked_visible(c,row,current[0]):
            result.append(describe(row, *current))
    return sorted(result, key=lambda x: (x['start'], x['child_id'], x['event_id']))


def apply_batch(c, template_id, body, model, now, sync):
    # Called inside a single transaction (write transaction for confirm only).
    template = c.execute('SELECT name,items,revision FROM packing_templates WHERE id=?', (template_id,)).fetchone()
    if template is None:
        fail('packing_template_changed')
    draft = json.loads(template['items'])
    updates, result, snapshots = [], [], []
    for event_id in sorted(body.event_ids):
        row = c.execute(SELECT + ' AND e.id=?', (event_id,)).fetchone()
        current = eligible(row, model, now)
        if not current or not linked_visible(c,row,current[0]):
            fail('calendar_conflict')
        event, start = current
        merged = merge_material(event.material, draft)
        # Bind the preview to the actual edit history as well as current data.
        # An intervening edit reverted to the original bytes still invalidates it.
        last = c.execute(
            "SELECT COALESCE(MAX(id),0) FROM history_log WHERE entity='event' AND entity_id=?",
            (event_id,),
        ).fetchone()[0]
        snapshot=[event_id, row['child_id'], row['child_name'], row['data'], last]
        from .series_history import stay_revision
        linked=stay_revision(c,json.loads(row['data']))
        if linked is not None:snapshot.append(linked)
        snapshots.append(snapshot)
        added = merged[len(event.material):]
        result.append({**describe(row, event, start), 'added': added})
        if added:
            raw = json.loads(row['data'])
            raw['material'] = merged
            model.model_validate(raw)
            updates.append((json.dumps(raw, ensure_ascii=False, separators=(',', ':')), event_id))
    payload = [template_id, template['name'], template['items'], template['revision'], snapshots]
    revision = hashlib.sha256(json.dumps(payload, ensure_ascii=True, separators=(',', ':')).encode('ascii')).hexdigest()
    if body.confirm:
        if body.revision != revision:
            fail('calendar_conflict')
        if updates:
            c.executemany('UPDATE events SET data=? WHERE id=?', updates)
            sync(c)
    return {'revision': revision, 'confirmed': body.confirm, 'changed': bool(body.confirm and updates), 'targets': result}
