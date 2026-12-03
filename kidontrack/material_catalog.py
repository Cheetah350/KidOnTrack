"""Structured equipment catalogue and reusable, independent checklist drafts.

No legacy label-keyed packing check, event or offline grant is changed here.
Catalogue identities never depend on display strings; checklist lines snapshot
labels and quantities. A later explicit application must use these identities.
"""
import unicodedata
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

MAX_MATERIALS = 500
MAX_MODELS = 100
MAX_LINES = 80
Usage = Literal['individual','reusable','shareable']


def migrate_usage(c,table):
    if table not in ('material_catalog','structured_packing_lines','event_checklist_lines','transfer_checklist_lines'):
        raise ValueError('Unsupported material table')
    if 'usage' not in {row[1] for row in c.execute(f'PRAGMA table_info({table})')}:
        c.execute(f"""ALTER TABLE {table} ADD COLUMN usage TEXT NOT NULL DEFAULT 'individual'
            CHECK(usage IN ('individual','reusable','shareable'))""")


def usage_line(line,usage):
    # Preserve the digest of already-authorized default/legacy models.
    if usage!='individual':
        line['usage']=usage
    return line
Id = Annotated[int, Field(strict=True, ge=1, le=2**53-1)]
Revision = Annotated[int, Field(strict=True, ge=1, le=2**53-1)]
PathId = Annotated[int, Path(ge=1, le=2**53-1)]
ArchiveCursor = Annotated[int, Query(ge=0, le=2**53-1)]
ArchiveLimit = Annotated[int, Query(ge=1, le=50)]


def migrate(c):
    # Additive V16; do not infer identity from ambiguous old display labels.
    c.execute('''CREATE TABLE IF NOT EXISTS material_catalog(
        id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
        category TEXT NOT NULL, revision INTEGER NOT NULL DEFAULT 1,
        archived INTEGER NOT NULL DEFAULT 0 CHECK(archived IN (0,1)))''')
    c.execute('''CREATE TABLE IF NOT EXISTS structured_packing_models(
        id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
        revision INTEGER NOT NULL DEFAULT 1,
        archived INTEGER NOT NULL DEFAULT 0 CHECK(archived IN (0,1)))''')
    c.execute('''CREATE TABLE IF NOT EXISTS structured_packing_lines(
        model_id INTEGER NOT NULL REFERENCES structured_packing_models(id),
        material_id INTEGER NOT NULL REFERENCES material_catalog(id),
        position INTEGER NOT NULL, name TEXT NOT NULL, category TEXT NOT NULL,
        material_revision INTEGER NOT NULL, quantity INTEGER NOT NULL CHECK(quantity BETWEEN 1 AND 999),
        PRIMARY KEY(model_id,material_id), UNIQUE(model_id,position))''')
    migrate_usage(c,'material_catalog')
    migrate_usage(c,'structured_packing_lines')
    c.execute('CREATE INDEX IF NOT EXISTS idx_material_catalog_archive ON material_catalog(archived,id)')
    c.execute('CREATE INDEX IF NOT EXISTS idx_structured_models_archive ON structured_packing_models(archived,id)')


def clean(value):
    if any(unicodedata.category(ch) in ('Cc','Cs') for ch in value):
        raise ValueError('Invalid control character')
    return value.strip()


class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid')


class Material(Strict):
    name: str = Field(min_length=1, max_length=100)
    category: str = Field('', max_length=80)
    usage: Usage = 'individual'

    @field_validator('name','category')
    @classmethod
    def clean_text(cls, value):
        return clean(value)

    @field_validator('name')
    @classmethod
    def not_blank(cls, value):
        if not value:
            raise ValueError('Blank name')
        return value


class MaterialEdit(Material):
    revision: Revision


class Archive(Strict):
    revision: Revision
    archived: bool = Field(strict=True)


class Line(Strict):
    material_id: Id
    material_revision: Revision
    quantity: int = Field(strict=True, ge=1, le=999)


class Model(Strict):
    name: str = Field(min_length=1, max_length=80)
    lines: list[Line] = Field(min_length=1, max_length=MAX_LINES)

    @model_validator(mode='after')
    def valid(self):
        self.name = clean(self.name)
        if not self.name or len({line.material_id for line in self.lines}) != len(self.lines):
            raise ValueError('Blank name or duplicate identity')
        return self


class ModelEdit(Model):
    revision: Revision


def changed():
    raise HTTPException(409, 'packing_template_changed')


def limit():
    raise HTTPException(409, 'material_catalog_limit')


def material(c, id):
    row = c.execute('SELECT id,name,category,revision,archived,usage FROM material_catalog WHERE id=?',(id,)).fetchone()
    if row is None:
        changed()
    return dict(zip(('id','name','category','revision','archived','usage'), (*row[:4],bool(row[4]),row[5])))


def model(c, id):
    row = c.execute('SELECT id,name,revision,archived FROM structured_packing_models WHERE id=?',(id,)).fetchone()
    if row is None:
        changed()
    lines = c.execute('''SELECT material_id,material_revision,quantity,name,category,usage
        FROM structured_packing_lines WHERE model_id=? ORDER BY position''',(id,))
    return {'id':row[0],'name':row[1],'revision':row[2],'archived':bool(row[3]),
            'lines':[usage_line(dict(zip(('material_id','material_revision','quantity','name','category'),r[:5])),r[5]) for r in lines]}


def snapshots(c, lines):
    result = []
    for pos,line in enumerate(lines):
        item = material(c,line.material_id)
        if item['archived'] or item['revision'] != line.material_revision:
            changed()
        result.append((line.material_id,pos,item['name'],item['category'],item['revision'],line.quantity,item['usage']))
    return result


def replace_lines(c, id, rows):
    c.execute('DELETE FROM structured_packing_lines WHERE model_id=?',(id,))
    c.executemany('''INSERT INTO structured_packing_lines
        (model_id,material_id,position,name,category,material_revision,quantity,usage) VALUES(?,?,?,?,?,?,?,?)''',
        [(id,*row) for row in rows])


def material_summary(row):
    return dict(zip(('id','name','category','revision','archived','usage'),(*row[:4],bool(row[4]),row[5])))


def model_summary(row):
    return dict(zip(('id','name','revision','archived','item_count'),(*row[:3],bool(row[3]),row[4])))


def archive_page(rows, size, summarize):
    more=len(rows)>size
    rows=rows[:size]
    return {'items':[summarize(row) for row in rows], 'after_id':rows[-1][0] if more else None}


def router(parent, transaction):
    r = APIRouter(prefix='/structured-packing', dependencies=[Depends(parent)])

    @r.get('/materials')
    def list_materials(active_only:bool=False):
        with transaction() as c:
            if active_only:
                rows=c.execute('''SELECT id,name,category,revision,archived,usage FROM material_catalog
                    WHERE archived=0 ORDER BY category,name,id LIMIT ?''',(MAX_MATERIALS+1,)).fetchall()
            else:
                # Refuse the legacy combined view before sorting an arbitrarily large archive.
                if c.execute('SELECT COUNT(*) FROM (SELECT id FROM material_catalog LIMIT ?)',(MAX_MATERIALS+1,)).fetchone()[0]>MAX_MATERIALS:
                    raise HTTPException(413,'material_catalog_limit')
                rows=c.execute('''SELECT id,name,category,revision,archived,usage FROM material_catalog
                    ORDER BY archived,category,name,id LIMIT ?''',(MAX_MATERIALS+1,)).fetchall()
            if len(rows)>MAX_MATERIALS:
                raise HTTPException(413,'material_catalog_limit')
            return [material_summary(row) for row in rows]

    @r.get('/materials/archived')
    def archived_materials(after_id:ArchiveCursor=0,limit:ArchiveLimit=20):
        with transaction() as c:
            rows=c.execute('''SELECT id,name,category,revision,archived,usage FROM material_catalog
                WHERE archived=1 AND id>? ORDER BY id LIMIT ?''',(after_id,limit+1)).fetchall()
            return archive_page(rows,limit,material_summary)

    @r.post('/materials')
    def create_material(body: Material):
        with transaction(True) as c:
            if c.execute('SELECT COUNT(*) FROM material_catalog WHERE archived=0').fetchone()[0] >= MAX_MATERIALS:
                limit()
            id = c.execute('INSERT INTO material_catalog(name,category,usage) VALUES(?,?,?)',(body.name,body.category,body.usage)).lastrowid
            return material(c,id)

    @r.put('/materials/{id}')
    def edit_material(id: PathId, body: MaterialEdit):
        with transaction(True) as c:
            current = material(c,id)
            if current['archived'] or current['revision'] != body.revision:
                changed()
            usage=body.usage if 'usage' in body.model_fields_set else current['usage']
            if (current['name'],current['category'],current['usage']) != (body.name,body.category,usage):
                c.execute('UPDATE material_catalog SET name=?,category=?,usage=?,revision=revision+1 WHERE id=?',(body.name,body.category,usage,id))
            return material(c,id)

    @r.patch('/materials/{id}/archive')
    def archive_material(id: PathId, body: Archive):
        with transaction(True) as c:
            current = material(c,id)
            if current['revision'] != body.revision:
                changed()
            if current['archived'] != body.archived:
                if not body.archived and c.execute('SELECT COUNT(*) FROM material_catalog WHERE archived=0').fetchone()[0]>=MAX_MATERIALS:
                    limit()
                c.execute('UPDATE material_catalog SET archived=?,revision=revision+1 WHERE id=?',(body.archived,id))
            return material(c,id)

    @r.get('/models')
    def list_models(active_only:bool=False):
        with transaction() as c:
            if active_only:
                rows=c.execute('''SELECT m.id,m.name,m.revision,m.archived,
                    (SELECT COUNT(*) FROM structured_packing_lines WHERE model_id=m.id)
                    FROM structured_packing_models m WHERE m.archived=0
                    ORDER BY m.name,m.id LIMIT ?''',(MAX_MODELS+1,)).fetchall()
            else:
                if c.execute('SELECT COUNT(*) FROM (SELECT id FROM structured_packing_models LIMIT ?)',(MAX_MODELS+1,)).fetchone()[0]>MAX_MODELS:
                    raise HTTPException(413,'material_catalog_limit')
                rows=c.execute('''SELECT m.id,m.name,m.revision,m.archived,
                    (SELECT COUNT(*) FROM structured_packing_lines WHERE model_id=m.id)
                    FROM structured_packing_models m ORDER BY m.archived,m.name,m.id LIMIT ?''',(MAX_MODELS+1,)).fetchall()
            if len(rows)>MAX_MODELS:
                raise HTTPException(413,'material_catalog_limit')
            return [model_summary(row) for row in rows]

    @r.get('/models/archived')
    def archived_models(after_id:ArchiveCursor=0,limit:ArchiveLimit=20):
        with transaction() as c:
            rows=c.execute('''SELECT m.id,m.name,m.revision,m.archived,
                (SELECT COUNT(*) FROM structured_packing_lines WHERE model_id=m.id)
                FROM structured_packing_models m WHERE m.archived=1 AND m.id>?
                ORDER BY m.id LIMIT ?''',(after_id,limit+1)).fetchall()
            return archive_page(rows,limit,model_summary)

    @r.get('/models/{id}')
    def get_model(id: PathId):
        with transaction() as c:
            return model(c,id)

    @r.post('/models')
    def create_model(body: Model):
        with transaction(True) as c:
            if c.execute('SELECT COUNT(*) FROM structured_packing_models WHERE archived=0').fetchone()[0] >= MAX_MODELS:
                limit()
            rows = snapshots(c,body.lines)
            id = c.execute('INSERT INTO structured_packing_models(name) VALUES(?)',(body.name,)).lastrowid
            replace_lines(c,id,rows)
            return model(c,id)

    @r.put('/models/{id}')
    def edit_model(id: PathId, body: ModelEdit):
        with transaction(True) as c:
            current = model(c,id)
            if current['archived'] or current['revision'] != body.revision:
                changed()
            rows = snapshots(c,body.lines)
            previous = [(x['material_id'],pos,x['name'],x['category'],x['material_revision'],x['quantity'],x.get('usage','individual'))
                        for pos,x in enumerate(current['lines'])]
            if current['name'] != body.name or previous != rows:
                c.execute('UPDATE structured_packing_models SET name=?,revision=revision+1 WHERE id=?',(body.name,id))
                replace_lines(c,id,rows)
            return model(c,id)

    @r.patch('/models/{id}/archive')
    def archive_model(id: PathId, body: Archive):
        with transaction(True) as c:
            current = model(c,id)
            if current['revision'] != body.revision:
                changed()
            if current['archived'] != body.archived:
                if not body.archived and c.execute('SELECT COUNT(*) FROM structured_packing_models WHERE archived=0').fetchone()[0]>=MAX_MODELS:
                    limit()
                c.execute('UPDATE structured_packing_models SET archived=?,revision=revision+1 WHERE id=?',(body.archived,id))
            return model(c,id)

    return r
