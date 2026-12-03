"""Bounded read-only history of structured checklist snapshots."""
from typing import Annotated

from fastapi import Depends, HTTPException, Query

from .material_catalog import PathId

_TABLES = {
    'event': ('event_checklists','event_checklist_lines','event_checklist_history'),
    'transfer': ('transfer_checklists','transfer_checklist_lines','transfer_checklist_history'),
}
Cursor = Annotated[int | None, Query(ge=2,le=2**53-1)]
PageSize = Annotated[int, Query(ge=1,le=50)]


def history(c,kind,id,user,before_revision=None,limit=20):
    # Table names only come from the fixed internal mapping, never a request.
    parent,lines,log = _TABLES[kind]
    if user.get('scoped') or user['role'] not in ('parent','child'):
        raise HTTPException(403,'Forbidden')
    sql=f'SELECT id,created,revision FROM {parent} WHERE id=?'
    args=[id]
    if user['role']=='child':
        sql+=' AND child_id=? AND EXISTS(SELECT 1 FROM users WHERE id=? AND role=\'child\' AND active=1)'
        args.extend([user['id'],user['id']])
    row=c.execute(sql,args).fetchone()
    if row is None:
        raise HTTPException(404,'Not found')
    # Exclusive immutable revision cursor: new actions do not shift old pages.
    # Read header and entries inside the caller's consistent read transaction.
    cursor=before_revision if before_revision is not None else row['revision']+1
    entries=c.execute(f'''SELECT h.revision,h.changed,h.material_id,h.checked,l.name,l.quantity
        FROM {log} h LEFT JOIN {lines} l ON l.checklist_id=h.checklist_id AND l.material_id=h.material_id
        WHERE h.checklist_id=? AND h.revision<? ORDER BY h.revision DESC LIMIT ?''',(id,cursor,limit+1)).fetchall()
    more=len(entries)>limit
    entries=entries[:limit]
    result=[]
    for entry in entries:
        revision,changed,material_id,checked,name,quantity=entry
        action='cancel' if material_id is None else 'check' if checked else 'uncheck'
        item={'revision':revision,'changed':changed,'action':action}
        if material_id is not None:
            item.update(material_id=material_id,name=name,quantity=quantity)
        result.append(item)
    return {'created':row['created'],'revision':row['revision'],'entries':result,
            'before_revision':result[-1]['revision'] if more else None}


def register(router,actor,transaction,kind):
    # Resolve the closed table set at registration, not from an HTTP parameter.
    if kind not in _TABLES:
        raise ValueError('Unknown checklist kind')

    @router.get('/{id}/history')
    def get_history(id:PathId,before_revision:Cursor=None,limit:PageSize=20,u=Depends(actor)):
        with transaction() as c:
            return history(c,kind,id,u,before_revision,limit)
