"""Reusable equipment drafts; no live links to event series or packing checks."""
import json
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, model_validator

MAX_TEMPLATES = 100
MAX_ITEMS = 80
MAX_DRAFT_UNITS = 2000


def migrate(c):
    c.execute('''CREATE TABLE IF NOT EXISTS packing_templates(
        id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
        items TEXT NOT NULL, revision INTEGER NOT NULL DEFAULT 1)''')


class PackingTemplate(BaseModel):
    model_config = ConfigDict(extra='forbid')
    name: str = Field(min_length=1, max_length=80)
    items: list[Annotated[str, Field(min_length=1, max_length=100)]] = Field(min_length=1, max_length=MAX_ITEMS)

    @model_validator(mode='after')
    def validate_draft(self):
        self.name = self.name.strip()
        self.items = [item.strip() for item in self.items]
        if not self.name or any(not item for item in self.items):
            raise ValueError('Blank packing template name or item')
        if any(ord(ch) < 32 or ord(ch) == 127 for text in [self.name, *self.items] for ch in text):
            raise ValueError('Invalid control character')
        if any(',' in item for item in self.items) or len(set(self.items)) != len(self.items):
            raise ValueError('Duplicate item or ambiguous separator')
        if len(', '.join(self.items).encode('utf-16-le')) // 2 > MAX_DRAFT_UNITS:
            raise ValueError('Equipment draft too long')
        return self


class PackingEdit(PackingTemplate):
    revision: int = Field(ge=1)


def _view(row):
    return {'id': row[0], 'name': row[1], 'items': json.loads(row[2]), 'revision': row[3]}


def router(parent, transaction):
    # Full household admin only, including read access. No child/scoped-parent route.
    r = APIRouter(prefix='/packing-templates', dependencies=[Depends(parent)])

    @r.get('')
    def list_templates():
        with transaction() as c:
            return [_view(row) for row in c.execute('SELECT id,name,items,revision FROM packing_templates ORDER BY name,id')]

    @r.post('')
    def create_template(body: PackingTemplate):
        with transaction(True) as c:
            if c.execute('SELECT COUNT(*) FROM packing_templates').fetchone()[0] >= MAX_TEMPLATES:
                raise HTTPException(409, 'packing_template_limit')
            id = c.execute('INSERT INTO packing_templates(name,items) VALUES(?,?)',
                           (body.name, json.dumps(body.items, ensure_ascii=False))).lastrowid
        return {'id': id, **body.model_dump(), 'revision': 1}

    @r.put('/{id}')
    def edit_template(id: int, body: PackingEdit):
        with transaction(True) as c:
            updated = c.execute('UPDATE packing_templates SET name=?,items=?,revision=revision+1 WHERE id=? AND revision=?',
                                (body.name, json.dumps(body.items, ensure_ascii=False), id, body.revision))
            if updated.rowcount != 1:
                raise HTTPException(409, 'packing_template_changed')
        return {'id': id, 'name': body.name, 'items': body.items, 'revision': body.revision + 1}

    @r.delete('/{id}')
    def remove_template(id: int, revision: int = Query(ge=1)):
        # Events are independent copies. Deleting a draft cannot change a past or future event.
        with transaction(True) as c:
            if c.execute('DELETE FROM packing_templates WHERE id=? AND revision=?', (id, revision)).rowcount != 1:
                raise HTTPException(409, 'packing_template_changed')
        return {'ok': True}

    return r
