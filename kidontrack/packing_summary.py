"""Read-only material requirements grouped by stable catalogue identity."""
from datetime import timedelta

from fastapi import HTTPException

from . import event_checklists, transfer_checklists

MAX_SNAPSHOTS = 100


def group_requirements(snapshots):
    groups={}
    for kind,row in snapshots:
        for line in row['lines']:
            key=line['material_id']
            group=groups.setdefault(key,{'material_id':key,'required':0,'checked':0,'needs':[]})
            group['required']+=line['quantity']
            if line['checked']:
                group['checked']+=line['quantity']
            group['needs'].append({'kind':kind,'checklist_id':row['id'],'at':row['at'],
                'title':row['title'] if kind=='event' else row['from_name']+' → '+row['to_name'],
                'name':line['name'],'category':line['category'],'quantity':line['quantity'],'checked':line['checked'],'usage':line.get('usage','individual')})
    for group in groups.values():
        group['needs'].sort(key=lambda line:(line['at'],line['kind'],line['checklist_id']))
        kinds={line['usage'] for line in group['needs']}
        group['usage']=next(iter(kinds)) if len(kinds)==1 else 'mixed'
        # A peak single-occurrence requirement is a lower bound only, not a
        # stock count or proof that overlapping needs can share one object.
        group['minimum_quantity']=max(line['quantity'] for line in group['needs'])
    return sorted(groups.values(),key=lambda group:(group['needs'][0]['name'].casefold(),group['material_id']))


def summary(c,uid,day,planner,visible,now,zone):
    planner.require_child(c,uid)
    a=transfer_checklists.stamp(planner.day_boundary(day,zone))
    current=transfer_checklists.stamp(now)
    b=transfer_checklists.stamp(planner.day_boundary(day+timedelta(days=1),zone))
    snapshots=[]
    count=0
    for kind,table in (('event','event_checklists'),('transfer','transfer_checklists')):
        # Table names are fixed literals, never taken from the request.
        rows=c.execute(f"SELECT * FROM {table} WHERE child_id=? AND at>=? AND at<? AND at>? AND cancelled=0 ORDER BY at,id LIMIT ?",
                       (uid,a,b,current,MAX_SNAPSHOTS-count+1)).fetchall()
        count+=len(rows)
        if count>MAX_SNAPSHOTS:
            raise HTTPException(413,'family_overlay_limit')
        for row in rows:
            item=(event_checklists.view(c,row,planner,visible,now,zone) if kind=='event'
                  else transfer_checklists.view(c,row,planner,now,zone))
            if item['status']=='active':
                snapshots.append((kind,item))
    return {'day':day.isoformat(),'family_timezone':zone.key,'groups':group_requirements(snapshots)}
