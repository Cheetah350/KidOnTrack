"""Opt-in reminder jobs for incomplete activity checklist snapshots."""
from datetime import datetime,timedelta
from . import event_checklists as events, series_packing as rules


def valid(c,row,planner,visible,now,zone,expected=None):
    if row['cancelled'] or datetime.fromisoformat(row['at'])<=now:
        return None
    event=c.execute(events.SELECT_SERIES+' AND e.id=? AND e.child_id=?',(row['event_id'],row['child_id'])).fetchone()
    if event is None:
        return None
    state=rules.state(c,event)
    policy=state['rule']
    if not state['active'] or not policy.get('reminder_minutes') or row['model_id']!=policy['model_id'] or row['model_revision']!=policy['model_revision']:
        return None
    if expected is not None and expected!=state['revision']:
        return None
    if not c.execute('SELECT 1 FROM event_checklist_lines WHERE checklist_id=? AND checked=0 LIMIT 1',(row['id'],)).fetchone():
        return None
    if not events.effective(c,row,visible):
        return None
    due=datetime.fromisoformat(row['at'])-timedelta(minutes=policy['reminder_minutes'])
    return due,state['revision']


def schedule(c,uid,subscription,at,planner,visible,zone,add_job,stamp):
    # Only opted-in snapshots whose start falls in the maximum reminder window.
    rows=c.execute("""SELECT s.* FROM event_checklists s JOIN event_options o ON o.event_id=s.event_id
        WHERE s.child_id=? AND s.cancelled=0 AND s.at>? AND s.at<=?
          AND json_type(o.data,'$.packing_series_rule.reminder_minutes')='integer'
        ORDER BY s.at,s.id LIMIT 101""",(uid,events.stamp(at),events.stamp(at+timedelta(minutes=1442)))).fetchall()
    if len(rows)>100:
        return
    for row in rows:
        minutes=rules.options(c,row['event_id'])[rules.KEY].get('reminder_minutes')
        if type(minutes) is not int or not 1<=minutes<=1440:
            continue
        due=datetime.fromisoformat(row['at'])-timedelta(minutes=minutes)
        if not at-timedelta(minutes=5)<=due<=at+timedelta(minutes=2):
            continue
        current=valid(c,row,planner,visible,at,zone)
        if current:
            due,revision=current
            add_job(c,subscription,{'kind':'checklist','child':uid,'checklist':row['id'],'policy':revision},
                due,datetime.fromisoformat(row['at']))


def still_valid(c,source,recipient,job,planner,visible,now,zone,stamp):
    if recipient!=source['child']:
        return False
    row=c.execute('SELECT * FROM event_checklists WHERE id=? AND child_id=?',(source['checklist'],recipient)).fetchone()
    current=valid(c,row,planner,visible,now,zone,source['policy']) if row else None
    return bool(current and stamp(current[0])==source.get('original_due',job['due']))
