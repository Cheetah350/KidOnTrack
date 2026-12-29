"""Device-bound structured checklist grants with line-level concurrency."""
from datetime import datetime, timedelta
from fastapi import HTTPException
from . import event_checklists as events, transfer_checklists as transfers
from .checklist_history import _TABLES
from .checklist_sql import QUERIES

VERSIONS = {12: 'event', 13: 'transfer'}
MAX_ROWS = 100
MAX_LINES = 800


def effective(c,kind,row,planner,visible):
    return events.effective(c,row,visible) if kind=='event' else transfers.effective(c,row,planner)


def last_revision(c,kind,id,material):
    return c.execute(QUERIES[kind]['last_revision'],
                     (id,material)).fetchone()[0]


def line_revision(row,line,history):
    header=dict(row)
    # Other lines may change; this line's own history prevents ABA.
    header.pop('revision')
    line_data=dict(line)
    if line_data.get('usage')=='individual':
        line_data.pop('usage')
    return str(line['material_id'])+':'+transfers.digest([header,line_data,history])


def snapshot(c,uid,first,last,now,zone,planner,visible,grant=None):
    planner.require_child(c,uid)
    end=transfers.stamp(planner.day_boundary(last+timedelta(days=1),zone))
    start=transfers.stamp(now)
    out=[];count=0;line_count=0
    for version,kind in VERSIONS.items():
        queries=QUERIES[kind]
        rows=c.execute(queries['future_rows'],(uid,start,end,MAX_ROWS-count+1)).fetchall()
        count+=len(rows)
        if count>MAX_ROWS:
            raise HTTPException(413,'family_overlay_limit')
        for row in rows:
            day=datetime.fromisoformat(row['at']).astimezone(zone).date()
            if day<first or day>last:
                continue
            active=effective(c,kind,row,planner,visible)
            title=row['title'] if kind=='event' else row['from_name']+' → '+row['to_name']
            item={'kind':kind,'id':row['id'],'day':day.isoformat(),'at':row['at'],'title':title,
                  'model_name':row['model_name'],'status':'active' if active else 'conflict','lines':[]}
            if kind=='event':
                # The occurrence day can differ from the family's calendar date.
                item.update(event_id=row['event_id'],event_day=row['day'])
            for line in c.execute(queries['lines'],(row['id'],)):
                line_count+=1
                if line_count>MAX_LINES:
                    raise HTTPException(413,'family_overlay_limit')
                entry={k:line[k] for k in ('material_id','name','category','quantity')}
                entry['checked']=bool(line['checked'])
                entry['usage']=line['usage'] if 'usage' in line.keys() else 'individual'
                if active and grant is not None:
                    entry['grant']=grant(version,{'id':row['id'],'day':day.isoformat()},
                                         line_revision(row,line,last_revision(c,kind,row['id'],line['material_id'])))
                item['lines'].append(entry)
            out.append(item)
    return sorted(out,key=lambda item:(item['at'],item['kind'],item['id']))


def apply(c,version,capability,op,user,now,current,zone,planner,visible):
    kind=VERSIONS[version]
    id,day,revision=capability
    if user.get('scoped') or user['role']!='child' or type(op.checked) is not bool or any(
        getattr(op,k,None) is not None for k in ('steps','finish','personal')):
        return 'conflict'
    try:
        material,expected=revision.split(':',1)
        material=int(material)
        if not 1<=material<=2**53-1 or len(expected)!=64:
            return 'conflict'
    except (ValueError,TypeError):
        return 'conflict'
    queries=QUERIES[kind]
    uid=user['id']
    if not c.execute("SELECT 1 FROM users WHERE id=? AND active=1 AND role='child'",(uid,)).fetchone():
        return 'conflict'
    row=c.execute(queries['row'],(id,uid)).fetchone()
    if row is None or row['cancelled'] or transfers.stamp(now)>=row['at']:
        return 'conflict'
    if datetime.fromisoformat(row['at']).astimezone(zone).date()!=day or day<current:
        return 'conflict'
    line=c.execute(queries['line'],(id,material)).fetchone()
    if line is None or line_revision(row,line,last_revision(c,kind,id,material))!=revision:
        return 'conflict'
    if not effective(c,kind,row,planner,visible):
        return 'conflict'
    if day>current+timedelta(days=1):
        return 'not_due'
    if bool(line['checked'])!=op.checked:
        c.execute(queries['update_line'],(int(op.checked),id,material))
        c.execute(queries['bump'],(id,))
        c.execute(queries['append'],
                  (id,material,int(op.checked),uid,transfers.stamp(now),row['revision']+1))
    return 'applied'
