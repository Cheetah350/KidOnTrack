"""Independent, immutable material snapshots for visible future one-off events."""
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import Field, model_validator

from . import material_catalog as catalog, packing_batch
from .checklist_history import ListCursor, PageSize, list_page, exact_retry
from .transfer_checklists import Check, Cancel, Token, stamp, digest, scope, model_snapshot, conflict, forbidden

MAX_LIST = 100


def migrate(c):
    c.execute('''CREATE TABLE IF NOT EXISTS event_checklists(
        id INTEGER PRIMARY KEY AUTOINCREMENT, event_id INTEGER NOT NULL REFERENCES events(id),
        child_id INTEGER NOT NULL REFERENCES users(id), day TEXT NOT NULL, at TEXT NOT NULL,
        title TEXT NOT NULL, event_revision TEXT NOT NULL,
        model_id INTEGER NOT NULL REFERENCES structured_packing_models(id), model_revision INTEGER NOT NULL,
        model_name TEXT NOT NULL, created TEXT NOT NULL, revision INTEGER NOT NULL DEFAULT 1,
        cancelled INTEGER NOT NULL DEFAULT 0 CHECK(cancelled IN (0,1)))''')
    c.execute('''CREATE UNIQUE INDEX IF NOT EXISTS idx_active_event_checklist
        ON event_checklists(event_id,day) WHERE cancelled=0''')
    c.execute('''CREATE INDEX IF NOT EXISTS idx_event_checklists_child_at ON event_checklists(child_id,at,id)''')
    c.execute('''CREATE TABLE IF NOT EXISTS event_checklist_lines(
        checklist_id INTEGER NOT NULL REFERENCES event_checklists(id),
        material_id INTEGER NOT NULL REFERENCES material_catalog(id), position INTEGER NOT NULL,
        name TEXT NOT NULL, category TEXT NOT NULL, quantity INTEGER NOT NULL CHECK(quantity BETWEEN 1 AND 999),
        checked INTEGER NOT NULL DEFAULT 0 CHECK(checked IN (0,1)),
        PRIMARY KEY(checklist_id,material_id), UNIQUE(checklist_id,position))''')
    c.execute('''CREATE TABLE IF NOT EXISTS event_checklist_history(
        id INTEGER PRIMARY KEY AUTOINCREMENT, checklist_id INTEGER NOT NULL REFERENCES event_checklists(id),
        material_id INTEGER, checked INTEGER, actor_id INTEGER NOT NULL REFERENCES users(id),
        changed TEXT NOT NULL, revision INTEGER NOT NULL,
        UNIQUE(checklist_id,revision), FOREIGN KEY(checklist_id,material_id)
        REFERENCES event_checklist_lines(checklist_id,material_id),
        CHECK((material_id IS NULL AND checked IS NULL) OR
            (material_id IS NOT NULL AND checked IS NOT NULL AND checked IN (0,1))))''')


class Selection(catalog.Strict):
    model_id: catalog.Id
    child_ids: list[catalog.Id] = Field(min_length=1,max_length=20)

    @model_validator(mode='after')
    def distinct_children(self):
        if len(set(self.child_ids)) != len(self.child_ids):
            raise ValueError('Duplicate child')
        return self


class Review(Selection):
    event_ids: list[catalog.Id] = Field(min_length=1,max_length=20)
    confirm: bool = Field(False,strict=True)
    revision: Token | None = None

    @model_validator(mode='after')
    def valid_review(self):
        if len(set(self.event_ids)) != len(self.event_ids) or (self.confirm and self.revision is None):
            raise ValueError('Preview and distinct events required')
        return self


def event_revision(c,row):
    last = c.execute("SELECT COALESCE(MAX(id),0) FROM history_log WHERE entity IN ('event','event_options') AND entity_id=?",(row['id'],)).fetchone()[0]
    return digest([row['id'],row['child_id'],row['data'],last])


def describe(c,row,planner,visible,now,zone):
    current = packing_batch.eligible(row,planner.Event,now,days=32)
    if not current:
        return None
    event,start = current
    end = planner.day_boundary(now.astimezone(zone).date()+timedelta(days=31),zone)
    if start>=end:
        return None
    day = event.repeat.start
    # The series-local day is not necessarily the family civil day.
    if not visible(c,row['child_id'],row['id'],day):
        return None
    return {'event_id':row['id'],'child_id':row['child_id'],'child_name':row['child_name'],
            'title':event.title,'day':day.isoformat(),'at':stamp(start),
            'event_revision':event_revision(c,row)}


def candidates(c,body,planner,visible,now,zone):
    for uid in body.child_ids:
        planner.require_child(c,uid)
    marks = ','.join('?' for _ in body.child_ids)
    first = (now-timedelta(days=1)).date().isoformat()
    last = (now+timedelta(days=32)).date().isoformat()
    rows = c.execute(packing_batch.SELECT + f''' AND e.child_id IN ({marks})
        AND json_extract(e.data,'$.repeat.start') BETWEEN ? AND ?
        AND NOT EXISTS(SELECT 1 FROM event_checklists s WHERE s.event_id=e.id AND s.day=json_extract(e.data,'$.repeat.start') AND s.cancelled=0)
        ORDER BY e.id LIMIT 501''',(*body.child_ids,first,last)).fetchall()
    if len(rows)>500:
        raise HTTPException(413,'family_overlay_limit')
    result = [item for row in rows if (item:=describe(c,row,planner,visible,now,zone))]
    return sorted(result,key=lambda x:(x['at'],x['child_id'],x['event_id']))


def review(c,body,planner,visible,now,zone):
    model = model_snapshot(c,body.model_id)
    selected = []
    prior = []
    for uid in body.child_ids:
        planner.require_child(c,uid)
    for id in sorted(body.event_ids):
        row = c.execute(packing_batch.SELECT+' AND e.id=?',(id,)).fetchone()
        if not row or row['child_id'] not in body.child_ids:
            conflict()
        item = describe(c,row,planner,visible,now,zone)
        if item is None or c.execute('SELECT 1 FROM event_checklists WHERE event_id=? AND day=? AND cancelled=0',(id,item['day'])).fetchone():
            conflict()
        selected.append(item)
        prior.append(c.execute('SELECT COALESCE(MAX(id),0) FROM event_checklists WHERE event_id=? AND day=?',(id,item['day'])).fetchone()[0])
    revision = digest([model,selected,prior])
    result = {'revision':revision,'model':model,'events':selected,'confirmed':body.confirm,'ids':[],'family_timezone':zone.key}
    if not body.confirm:
        return result
    if body.revision != revision:
        conflict()
    for item in selected:
        id = c.execute('''INSERT INTO event_checklists(event_id,child_id,day,at,title,event_revision,
            model_id,model_revision,model_name,created) VALUES(?,?,?,?,?,?,?,?,?,?)''',
            (item['event_id'],item['child_id'],item['day'],item['at'],item['title'],item['event_revision'],
             model['id'],model['revision'],model['name'],stamp(now))).lastrowid
        c.executemany('''INSERT INTO event_checklist_lines(checklist_id,material_id,position,name,category,quantity)
            VALUES(?,?,?,?,?,?)''',[(id,line['material_id'],pos,line['name'],line['category'],line['quantity'])
                                   for pos,line in enumerate(model['lines'])])
        result['ids'].append(id)
    return result


def row_for(c,id,uid=None):
    row = c.execute('SELECT * FROM event_checklists WHERE id=?'+(' AND child_id=?' if uid is not None else ''),
                    (id,uid) if uid is not None else (id,)).fetchone()
    if row is None:
        raise HTTPException(404,'Not found')
    return row


def effective(c,row,visible):
    event = c.execute(packing_batch.SELECT+' AND e.id=? AND e.child_id=?',(row['event_id'],row['child_id'])).fetchone()
    return bool(event and event_revision(c,event)==row['event_revision'] and
                visible(c,row['child_id'],row['event_id'],date.fromisoformat(row['day'])))


def can_cancel(c,row,planner,visible,now,zone):
    if row['cancelled']:
        return False
    if stamp(now)<row['at']:
        return True
    event=c.execute(packing_batch.SELECT+' AND e.id=? AND e.child_id=?',(row['event_id'],row['child_id'])).fetchone()
    current=describe(c,event,planner,visible,now,zone) if event else None
    return bool(current and current['day']==row['day'] and current['event_revision']!=row['event_revision'])


def view(c,row,planner,visible,now,zone):
    item = dict(row)
    item.pop('event_revision')
    item['family_timezone'] = zone.key
    item['cancelled'] = bool(item['cancelled'])
    item['status'] = ('cancelled' if item['cancelled'] else 'past' if stamp(now)>=item['at'] else
                      'active' if effective(c,row,visible) else 'conflict')
    item['editable'] = item['status']=='active'
    item['can_cancel'] = can_cancel(c,row,planner,visible,now,zone)
    if item['status']=='past' and item['can_cancel']:
        item['status']='conflict'
    item['lines'] = [{'material_id':r[0],'name':r[1],'category':r[2],'quantity':r[3],'checked':bool(r[4])}
                     for r in c.execute('SELECT material_id,name,category,quantity,checked FROM event_checklist_lines WHERE checklist_id=? ORDER BY position',(item['id'],))]
    return item


def router(actor,parent,transaction,planner,visible,zone,clock=lambda:datetime.now(timezone.utc)):
    r = APIRouter(prefix='/event-checklists')
    from .checklist_history import register as register_history
    register_history(r,actor,transaction,'event')

    @r.post('/candidates')
    def list_candidates(body: Selection,request:Request,u=Depends(parent)):
        with transaction() as c:
            result = {'model':model_snapshot(c,body.model_id),'events':candidates(c,body,planner,visible,clock(),zone),'family_timezone':zone.key}
        request.state.family_read_only=True
        return result

    @r.post('/review')
    def apply(body: Review,request:Request,u=Depends(parent)):
        with transaction(body.confirm) as c:
            result = review(c,body,planner,visible,clock(),zone)
        request.state.family_read_only=not body.confirm
        return result

    @r.get('')
    def listing(child_id:int,first:date,last:date,u=Depends(actor)):
        scope(u,child_id)
        if not date(1900,1,1)<=first<=last<=date(2200,12,31) or (last-first).days>30:
            raise HTTPException(422,'family_overlay_limit')
        with transaction() as c:
            planner.require_child(c,child_id)
            a = stamp(planner.day_boundary(first,zone));b = stamp(planner.day_boundary(last+timedelta(days=1),zone))
            rows = c.execute('SELECT * FROM event_checklists WHERE child_id=? AND at>=? AND at<? ORDER BY at,id LIMIT ?',
                             (child_id,a,b,MAX_LIST+1)).fetchall()
            if len(rows)>MAX_LIST:
                raise HTTPException(413,'family_overlay_limit')
            now=clock()
            return [view(c,row,planner,visible,now,zone) for row in rows]

    @r.get('/page')
    def listing_page(child_id:int,first:date,last:date,after_id:ListCursor=None,limit:PageSize=20,u=Depends(actor)):
        scope(u,child_id)
        if not date(1900,1,1)<=first<=last<=date(2200,12,31) or (last-first).days>30:
            raise HTTPException(422,'family_overlay_limit')
        with transaction() as c:
            planner.require_child(c,child_id)
            a = stamp(planner.day_boundary(first,zone));b = stamp(planner.day_boundary(last+timedelta(days=1),zone))
            now=clock()
            return list_page(c,'event',child_id,a,b,after_id,limit,lambda row:view(c,row,planner,visible,now,zone))

    @r.put('/{id}/check')
    def set_check(id:catalog.PathId,body:Check,u=Depends(actor)):
        if u.get('scoped') or u['role']!='child':
            forbidden()
        with transaction(True) as c:
            row=row_for(c,id,u['id']);now=clock()
            planner.require_child(c,u['id'])
            if row['cancelled'] or stamp(now)>=row['at'] or not effective(c,row,visible):
                conflict()
            if row['revision']!=body.revision:
                if exact_retry(c,'event',row,body,u['id']):
                    return view(c,row,planner,visible,now,zone)
                conflict()
            line=c.execute('SELECT checked FROM event_checklist_lines WHERE checklist_id=? AND material_id=?',(id,body.material_id)).fetchone()
            if line is None:
                raise HTTPException(422,'Vérifie les champs du formulaire.')
            if bool(line[0])!=body.checked:
                c.execute('UPDATE event_checklist_lines SET checked=? WHERE checklist_id=? AND material_id=?',(body.checked,id,body.material_id))
                c.execute('UPDATE event_checklists SET revision=revision+1 WHERE id=?',(id,))
                c.execute('INSERT INTO event_checklist_history(checklist_id,material_id,checked,actor_id,changed,revision) VALUES(?,?,?,?,?,?)',
                          (id,body.material_id,body.checked,u['id'],stamp(now),body.revision+1))
            return view(c,row_for(c,id),planner,visible,now,zone)

    @r.post('/{id}/cancel')
    def cancel(id:catalog.PathId,body:Cancel,request:Request,u=Depends(parent)):
        with transaction(True) as c:
            row=row_for(c,id);now=clock()
            if row['revision']!=body.revision or not (row['cancelled'] or can_cancel(c,row,planner,visible,now,zone)):
                conflict()
            if not row['cancelled']:
                c.execute('UPDATE event_checklists SET cancelled=1,revision=revision+1 WHERE id=?',(id,))
                c.execute('INSERT INTO event_checklist_history(checklist_id,actor_id,changed,revision) VALUES(?,?,?,?)',
                          (id,u['id'],stamp(now),body.revision+1))
            request.state.family_read_only=bool(row['cancelled'])
            return view(c,row_for(c,id),planner,visible,now,zone)

    return r
