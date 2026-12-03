"""Explicit, revision-bound material checklists for real future custody transitions.

Only direct assigned-to-assigned boundaries are candidates. No implicit
recurrence, legacy name-keyed check migration or offline write grant.
"""
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import Field, model_validator

from . import material_catalog as catalog
from .checklist_history import ListCursor, PageSize, list_page, exact_retry

MAX_CANDIDATES = 500
MAX_SELECTED = 20
MAX_LIST = 100
Token = Annotated[str, Field(pattern=r'^[a-f0-9]{64}$')]


def migrate(c):
    c.execute('''CREATE TABLE IF NOT EXISTS transfer_checklists(
        id INTEGER PRIMARY KEY AUTOINCREMENT, child_id INTEGER NOT NULL REFERENCES users(id),
        at TEXT NOT NULL, from_home_id INTEGER NOT NULL REFERENCES homes(id),
        to_home_id INTEGER NOT NULL REFERENCES homes(id), from_name TEXT NOT NULL, to_name TEXT NOT NULL,
        model_id INTEGER NOT NULL REFERENCES structured_packing_models(id), model_revision INTEGER NOT NULL,
        model_name TEXT NOT NULL, created TEXT NOT NULL, revision INTEGER NOT NULL DEFAULT 1,
        cancelled INTEGER NOT NULL DEFAULT 0 CHECK(cancelled IN (0,1)), context_revision INTEGER)''')
    if 'context_revision' not in {r[1] for r in c.execute('PRAGMA table_info(transfer_checklists)')}:
        # Never backdate authorization for a snapshot created before this guard.
        c.execute('ALTER TABLE transfer_checklists ADD COLUMN context_revision INTEGER')
    c.execute('CREATE INDEX IF NOT EXISTS idx_history_child_entity_id ON history_log(child_id,entity,id)')
    c.execute('''CREATE UNIQUE INDEX IF NOT EXISTS idx_active_transfer_checklist
        ON transfer_checklists(child_id,at) WHERE cancelled=0''')
    c.execute('''CREATE INDEX IF NOT EXISTS idx_transfer_checklists_child_at ON transfer_checklists(child_id,at,id)''')
    c.execute('''CREATE TABLE IF NOT EXISTS transfer_checklist_lines(
        checklist_id INTEGER NOT NULL REFERENCES transfer_checklists(id),
        material_id INTEGER NOT NULL REFERENCES material_catalog(id), position INTEGER NOT NULL,
        name TEXT NOT NULL, category TEXT NOT NULL, quantity INTEGER NOT NULL CHECK(quantity BETWEEN 1 AND 999),
        checked INTEGER NOT NULL DEFAULT 0 CHECK(checked IN (0,1)),
        PRIMARY KEY(checklist_id,material_id), UNIQUE(checklist_id,position))''')
    c.execute('''CREATE TABLE IF NOT EXISTS transfer_checklist_history(
        id INTEGER PRIMARY KEY AUTOINCREMENT, checklist_id INTEGER NOT NULL REFERENCES transfer_checklists(id),
        material_id INTEGER, checked INTEGER, actor_id INTEGER NOT NULL REFERENCES users(id),
        changed TEXT NOT NULL, revision INTEGER NOT NULL,
        UNIQUE(checklist_id,revision), FOREIGN KEY(checklist_id,material_id)
        REFERENCES transfer_checklist_lines(checklist_id,material_id),
        CHECK((material_id IS NULL AND checked IS NULL) OR (material_id IS NOT NULL AND checked IS NOT NULL AND checked IN (0,1))))''')

    catalog.migrate_usage(c,'transfer_checklist_lines')
    c.execute('CREATE INDEX IF NOT EXISTS idx_transfer_checklist_line_history ON transfer_checklist_history(checklist_id,material_id,revision)')


def stamp(value):
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError('Expected aware transfer instant')
    return value.astimezone(timezone.utc).isoformat(timespec='microseconds')


def digest(value):
    return hashlib.sha256(json.dumps(value,ensure_ascii=True,separators=(',',':'),sort_keys=True).encode('ascii')).hexdigest()


def conflict():
    raise HTTPException(409,'calendar_conflict')


def forbidden():
    raise HTTPException(403,'Forbidden')


class Selection(catalog.Strict):
    child_ids: list[catalog.Id] = Field(min_length=1,max_length=20)
    model_id: catalog.Id
    days: int = Field(31,strict=True,ge=1,le=31)

    @model_validator(mode='after')
    def valid(self):
        if len(set(self.child_ids)) != len(self.child_ids):
            raise ValueError('Duplicate child')
        return self


class Review(Selection):
    transfers: list[Token] = Field(min_length=1,max_length=MAX_SELECTED)
    confirm: bool = Field(False,strict=True)
    revision: Token | None = None

    @model_validator(mode='after')
    def valid_review(self):
        if len(set(self.transfers)) != len(self.transfers) or (self.confirm and self.revision is None):
            raise ValueError('Preview and distinct transfers required')
        return self


class Check(catalog.Strict):
    material_id: catalog.Id
    revision: catalog.Revision
    checked: bool = Field(strict=True)


class Cancel(catalog.Strict):
    revision: catalog.Revision


def model_snapshot(c,id):
    model = catalog.model(c,id)
    if model['archived'] or not model['lines']:
        catalog.changed()
    for line in model['lines']:
        current = catalog.material(c,line['material_id'])
        if current['archived'] or current['revision'] != line['material_revision']:
            catalog.changed()
    return model


def candidates(c,body,planner,now,zone):
    first = now.astimezone(zone).date()
    last = first + timedelta(days=body.days-1)
    end = planner.day_boundary(last+timedelta(days=1),zone)
    result = []
    for uid in sorted(body.child_ids):
        planner.require_child(c,uid)
        child = c.execute('SELECT name FROM users WHERE id=?',(uid,)).fetchone()[0]
        active = {r[0] for r in c.execute('SELECT at FROM transfer_checklists WHERE child_id=? AND at>? AND at<? AND cancelled=0',(uid,stamp(now),stamp(end)))}
        # Include the previous civil day so a real midnight boundary is not
        # mistaken for an artificial clipped start of the preview range.
        segments = planner.preview_custody(c,uid,first-timedelta(days=1),last)
        for left,right in zip(segments,segments[1:]):
            at = datetime.fromisoformat(right['start'])
            if datetime.fromisoformat(left['end']) != at or not now < at < end:
                continue
            if left['status']!='assigned' or right['status']!='assigned' or left['home_id']==right['home_id']:
                continue
            when = stamp(at)
            if when in active:
                continue
            planner.require_home(c,uid,left['home_id']);planner.require_home(c,uid,right['home_id'])
            result.append({'key':digest([uid,when,left['home_id'],right['home_id']]),'child_id':uid,'child_name':child,
                           'at':when,'from_home_id':left['home_id'],'from_name':left['name'],
                           'to_home_id':right['home_id'],'to_name':right['name']})
            if len(result)>MAX_CANDIDATES:
                raise HTTPException(413,'family_overlay_limit')
    return sorted(result,key=lambda x:(x['at'],x['child_id'],x['key']))


def context_revision(c,uid):
    return c.execute("SELECT COALESCE(MAX(id),0) FROM history_log WHERE child_id=? AND entity IN ('custody','event','event_options')",(uid,)).fetchone()[0]


def review(c,body,planner,now,zone):
    model = model_snapshot(c,body.model_id)
    wanted = set(body.transfers)
    selected = [x for x in candidates(c,body,planner,now,zone) if x['key'] in wanted]
    if len(selected)!=len(wanted):
        conflict()
    histories = [[uid,context_revision(c,uid)] for uid in sorted({x['child_id'] for x in selected})]
    prior = [c.execute('SELECT COALESCE(MAX(id),0) FROM transfer_checklists WHERE child_id=? AND at=?',
                       (item['child_id'],item['at'])).fetchone()[0] for item in selected]
    revision = digest([model,selected,histories,prior])
    result = {'revision':revision,'model':model,'transfers':selected,'confirmed':body.confirm,'ids':[],
              'family_timezone':zone.key}
    if not body.confirm:
        return result
    if body.revision != revision:
        conflict()
    for item in selected:
        result['ids'].append(insert_snapshot(c,item,model,now,dict(histories)[item['child_id']]))
    return result


def insert_snapshot(c,item,model,now,context):
    id = c.execute('''INSERT INTO transfer_checklists(child_id,at,from_home_id,to_home_id,from_name,to_name,
            model_id,model_revision,model_name,created,context_revision) VALUES(?,?,?,?,?,?,?,?,?,?,?)''',
            (item['child_id'],item['at'],item['from_home_id'],item['to_home_id'],item['from_name'],item['to_name'],
             model['id'],model['revision'],model['name'],stamp(now),context)).lastrowid
    c.executemany('''INSERT INTO transfer_checklist_lines(checklist_id,material_id,position,name,category,quantity,usage)
        VALUES(?,?,?,?,?,?,?)''',[(id,line['material_id'],pos,line['name'],line['category'],line['quantity'],line.get('usage','individual'))
                                for pos,line in enumerate(model['lines'])])
    return id


def row_for(c,id):
    row = c.execute('SELECT * FROM transfer_checklists WHERE id=?',(id,)).fetchone()
    if row is None:
        raise HTTPException(404,'Not found')
    return row


def scope(actor,uid):
    if actor.get('scoped') or (actor['role']!='parent' and not (actor['role']=='child' and actor['id']==uid)):
        forbidden()


def effective(c,row,planner):
    at = datetime.fromisoformat(row['at'])
    uid = row['child_id']
    if row['context_revision'] is None or row['context_revision']!=context_revision(c,uid):
        return False
    before = planner.context_at(c,uid,at-timedelta(microseconds=1))
    after = planner.context_at(c,uid,at)
    return (before['status']==after['status']=='assigned' and before['home_id']==row['from_home_id']
            and after['home_id']==row['to_home_id'])


def view(c,row,planner,now,zone):
    item = dict(row)
    item.pop('context_revision')
    item['family_timezone'] = zone.key
    item['cancelled'] = bool(item['cancelled'])
    item['status'] = ('cancelled' if item['cancelled'] else 'past' if stamp(now)>=item['at'] else
                      'active' if effective(c,row,planner) else 'conflict')
    item['editable'] = item['status']=='active'
    item['lines'] = [catalog.usage_line({'material_id':r[0],'name':r[1],'category':r[2],'quantity':r[3],'checked':bool(r[4])},r[5])
                     for r in c.execute('SELECT material_id,name,category,quantity,checked,usage FROM transfer_checklist_lines WHERE checklist_id=? ORDER BY position',(item['id'],))]
    return item


def check(c,id,body,actor,planner,now,zone):
    if actor.get('scoped') or actor['role']!='child':
        forbidden()
    row = c.execute('SELECT * FROM transfer_checklists WHERE id=? AND child_id=?',(id,actor['id'])).fetchone()
    if row is None:
        raise HTTPException(404,'Not found')
    planner.require_child(c,actor['id'])
    if row['cancelled'] or stamp(now)>=row['at'] or not effective(c,row,planner):
        conflict()
    if row['revision']!=body.revision:
        if exact_retry(c,'transfer',row,body,actor['id']):
            return view(c,row,planner,now,zone)
        conflict()
    line = c.execute('SELECT checked FROM transfer_checklist_lines WHERE checklist_id=? AND material_id=?',(id,body.material_id)).fetchone()
    if line is None:
        raise HTTPException(422,'Vérifie les champs du formulaire.')
    if bool(line[0])!=body.checked:
        c.execute('UPDATE transfer_checklist_lines SET checked=? WHERE checklist_id=? AND material_id=?',(body.checked,id,body.material_id))
        c.execute('UPDATE transfer_checklists SET revision=revision+1 WHERE id=?',(id,))
        c.execute('INSERT INTO transfer_checklist_history(checklist_id,material_id,checked,actor_id,changed,revision) VALUES(?,?,?,?,?,?)',
                  (id,body.material_id,body.checked,actor['id'],stamp(now),body.revision+1))
    return view(c,row_for(c,id),planner,now,zone)


def router(actor,parent,transaction,planner,zone,clock=lambda:datetime.now(timezone.utc)):
    r = APIRouter(prefix='/transfer-checklists')
    from .checklist_history import register as register_history
    register_history(r,actor,transaction,'transfer')

    @r.post('/candidates')
    def list_candidates(body: Selection,request:Request,u=Depends(parent)):
        with transaction() as c:
            model = model_snapshot(c,body.model_id)
            result = {'model':model,'transfers':candidates(c,body,planner,clock(),zone),'family_timezone':zone.key}
        request.state.family_read_only=True
        return result

    @r.post('/review')
    def apply(body: Review,request:Request,u=Depends(parent)):
        with transaction(body.confirm) as c:
            result = review(c,body,planner,clock(),zone)
        request.state.family_read_only=not body.confirm
        return result

    @r.get('')
    def listing(child_id: int,first:date,last:date,u=Depends(actor)):
        scope(u,child_id)
        if not date(1900,1,1)<=first<=last<=date(2200,12,31) or (last-first).days>30:
            raise HTTPException(422,'family_overlay_limit')
        with transaction() as c:
            planner.require_child(c,child_id)
            a = stamp(planner.day_boundary(first,zone));b = stamp(planner.day_boundary(last+timedelta(days=1),zone))
            rows = c.execute('SELECT * FROM transfer_checklists WHERE child_id=? AND at>=? AND at<? ORDER BY at,id LIMIT ?',
                             (child_id,a,b,MAX_LIST+1)).fetchall()
            if len(rows)>MAX_LIST:
                raise HTTPException(413,'family_overlay_limit')
            now=clock()
            return [view(c,row,planner,now,zone) for row in rows]

    @r.get('/page')
    def listing_page(child_id: int,first:date,last:date,after_id:ListCursor=None,limit:PageSize=20,u=Depends(actor)):
        scope(u,child_id)
        if not date(1900,1,1)<=first<=last<=date(2200,12,31) or (last-first).days>30:
            raise HTTPException(422,'family_overlay_limit')
        with transaction() as c:
            planner.require_child(c,child_id)
            a = stamp(planner.day_boundary(first,zone));b = stamp(planner.day_boundary(last+timedelta(days=1),zone))
            now=clock()
            return list_page(c,'transfer',child_id,a,b,after_id,limit,lambda row:view(c,row,planner,now,zone))

    @r.put('/{id}/check')
    def set_check(id:catalog.PathId,body:Check,u=Depends(actor)):
        with transaction(True) as c:
            return check(c,id,body,u,planner,clock(),zone)

    @r.post('/{id}/cancel')
    def cancel(id:catalog.PathId,body:Cancel,request:Request,u=Depends(parent)):
        with transaction(True) as c:
            row=row_for(c,id);now=clock()
            if row['revision']!=body.revision or stamp(now)>=row['at']:
                conflict()
            if not row['cancelled']:
                c.execute('UPDATE transfer_checklists SET cancelled=1,revision=revision+1 WHERE id=?',(id,))
                c.execute('INSERT INTO transfer_checklist_history(checklist_id,actor_id,changed,revision) VALUES(?,?,?,?)',
                          (id,u['id'],stamp(now),body.revision+1))
            request.state.family_read_only=bool(row['cancelled'])
            return view(c,row_for(c,id),planner,now,zone)

    return r
