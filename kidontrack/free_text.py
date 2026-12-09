"""Append-only manual event/note translations, separate from scheduling identity.

Notes have immutable source bodies. Event variants follow the effective title of
an occurrence, including exceptions. Only authorized presentation paths request
this optional projection; scheduling, exports and grants keep the original.
"""
import json
from datetime import date
from fastapi import Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from . import db
from .localization import Language
from .task_text import MAX_VARIANT_BYTES, digest


class Edit(BaseModel):
    model_config = ConfigDict(extra='forbid')
    revision: str = Field(pattern=r'^[a-f0-9]{64}$')
    text: str = Field('', max_length=1000)


def latest(c, entity, identity, child_id, *, day=None, before=None):
    row = c.execute('''SELECT id,data FROM history_log WHERE entity=? AND entity_id=?
        AND child_id=? AND action=? AND id<=? ORDER BY id DESC LIMIT 1''',
        (entity, identity, child_id, str(day) if day is not None else 'manual_text',
         before if before is not None else 9223372036854775807)).fetchone()
    return (row['id'], json.loads(row['data'])) if row else (None, {})


def project(original, variants):
    source = digest(original)
    current = {lang: item['text'] for lang, item in variants.items() if item['source'] == source}
    return {'text_variants': current} if current else {}


def event_projection(c, identity, child_id, original, variants, *, day=None, before=None):
    current = project(original, variants).get('text_variants', {})
    if day is not None:
        _, scoped = latest(c, 'occurrence_text', identity, child_id, day=day, before=before)
        current.update(project(original, scoped).get('text_variants', {}))
    return {'text_variants': current} if current else {}


class Projection:
    """Bound optional text per response without changing scheduling identities."""
    def __init__(self, budget=256 * 1024):
        self.remaining = budget
        self.limited = False

    def add(self, row, fields):
        if not fields:
            return
        size = len(json.dumps(fields, ensure_ascii=False).encode())
        if size > self.remaining:
            self.limited = True
            return
        row.update(fields)
        self.remaining -= size


def state(c, entity, identity, child_id, original, source_version=None, *, day=None):
    version, variants = latest(c, entity, identity, child_id, day=day)
    source = digest(original)
    return {'original': original, 'source': source, 'variants': variants,
            'revision': digest([source, source_version, version])}


def change(c, entity, identity, child_id, original, source_version, lang, edit, max_length, *, day=None):
    current = state(c, entity, identity, child_id, original, source_version, day=day)
    if edit.revision != current['revision']:
        raise HTTPException(409, 'calendar_conflict')
    if len(edit.text) > max_length or edit.text and not edit.text.strip():
        raise HTTPException(422, 'Vérifie les champs du formulaire.')
    variants = dict(current['variants'])
    if edit.text:
        variants[lang] = {'text': edit.text, 'source': current['source']}
    else:
        variants.pop(lang, None)
    if variants != current['variants']:
        encoded = json.dumps(variants, ensure_ascii=False, separators=(',', ':'))
        if len(encoded.encode()) > MAX_VARIANT_BYTES:
            raise HTTPException(413, 'task_text_limit')
        c.execute('''INSERT INTO history_log(entity,entity_id,child_id,changed,data,action)
            VALUES(?,?,?,?,?,?)''', (entity, identity, child_id, db.now(), encoded,
                                     str(day) if day is not None else 'manual_text'))
    return state(c, entity, identity, child_id, original, source_version, day=day)


def register(router, parent):
    def source(c, kind, identity):
        if kind == 'event':
            row = c.execute('''SELECT e.child_id,e.data,
                (SELECT MAX(v.id) FROM series_versions v WHERE v.event_id=e.id AND v.day IS NULL) version
                FROM events e WHERE e.id=? AND e.archived=0''', (identity,)).fetchone()
            if row:
                event = json.loads(row['data'])
                # Imported official names are not invented or translated by the app.
                if event['kind'] not in ('holiday', 'public_holiday'):
                    return 'event_text', identity, row['child_id'], event['title'], row['version']
        elif kind == 'note':
            row = c.execute('SELECT child_id,body FROM family_notes WHERE id=?', (identity,)).fetchone()
            if row:
                return 'note_text', identity, row['child_id'], row['body'], None
        raise HTTPException(404, 'Not found')

    def occurrence_source(c, identity, day):
        from .event_occurrences import state as occurrence_state
        series, occurrence = occurrence_state(c, identity, day)
        if not occurrence['editable'] or occurrence['status'] != 'modified':
            raise HTTPException(409, 'Occurrence not editable')
        return ('occurrence_text', identity, series.child_id, occurrence['event']['title'],
                [str(day), occurrence['revision']])

    @router.get('/free-text/occurrence/{identity}/{day}')
    def get_occurrence_text(identity: int, day: date, u=Depends(parent)):
        with db.tx(snapshot=True) as c:
            return state(c, *occurrence_source(c, identity, day), day=day)

    @router.put('/free-text/occurrence/{identity}/{day}/{lang}')
    def edit_occurrence_text(identity: int, day: date, lang: Language, b: Edit, u=Depends(parent)):
        with db.tx(True) as c:
            return change(c, *occurrence_source(c, identity, day), lang, b, 120, day=day)

    @router.get('/free-text/{kind}/{identity}')
    def get_text(kind: str, identity: int, u=Depends(parent)):
        with db.tx(snapshot=True) as c:
            return state(c, *source(c, kind, identity))

    @router.put('/free-text/{kind}/{identity}/{lang}')
    def edit_text(kind: str, identity: int, lang: Language, b: Edit, u=Depends(parent)):
        with db.tx(True) as c:
            return change(c, *source(c, kind, identity), lang, b, 120 if kind == 'event' else 1000)
