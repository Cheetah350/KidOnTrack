from datetime import date
from test_app import clients,create_child,child
from kidontrack import timetable

def test_grid_preview_week_ab_and_material(clients):
    p=clients;uid=create_child(p,'Alex')
    assert p.put('/api/family/subject-material',json={'child_id':uid,'subject':'Math','items':['Calculator']}).status_code==200
    body={'child_id':uid,'content':'start\tend\tlundi\tdinsdag\n08:00\t08:50\tMath\tScience\n09:00\t09:50\t-\tEnglish','week_start':'2026-12-07','until':'2027-01-30','interval':2}
    url='/api/family/timetable/preview'
    r=p.post(url,json=body);assert r.status_code==200,r.text
    rows=r.json()['events'];assert len(rows)==3
    assert rows[0]['material']==['Calculator'] and rows[0]['repeat']['interval']==2
    assert rows[1]['repeat']['start']=='2026-12-08'
    assert not p.get('/api/planner/series',params={'child_id':uid}).json()
    assert p.post('/api/planner/import/confirm',json={'child_id':uid,'events':rows}).json()['inserted']==3
    assert child('Alex').post(url,json=body).status_code==403
    assert p.post(url,json={**body,'week_start':'2026-12-08'}).status_code==400
    assert p.post(url,json={**body,'content':body['content']+'\n08:30\t09:00\tConflict\t-'}).status_code==400

def test_offline_days_preference(clients):
    uid=create_child(clients,'Alex');alex=child('Alex')
    assert alex.put('/api/family/options',json={'offline':True,'offline_days':7}).status_code==200
    assert alex.get('/api/family/options').json()['offline_days']==7
    assert alex.put('/api/family/options',json={'offline_days':8}).status_code==422
