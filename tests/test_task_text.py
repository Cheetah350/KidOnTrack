"""RC1 A17: explicit manual variants, stable original text and offline identities."""
import json

from kidontrack import task_text
from kidontrack.localization import LANGUAGES, message, number_message
from test_app import clients, create_child, child, make_task, items
from test_offline_window import pair, window, BASE


def test_manual_variants_survive_offline_and_completion(clients,monkeypatch):
    p=clients;uid=create_child(p,'Alex');other=create_child(p,'Casey')
    tid,body=make_task(p,[uid],title='Original task',description='Original details')
    opts=f'/api/family/task-options/{tid}';path=f'/api/family/task-text/{tid}'
    assert p.put(opts,json={'steps':['Original step']}).status_code==200
    before=p.get(path).json();assert before['original']=={'title':'Original task','description':'Original details','steps':['Original step']}
    edit={'revision':before['revision'],'title':'Nederlandse taak','description':'Nederlandse uitleg','steps':{'Original step':'Nederlandse stap'}}
    invalid={**edit,'steps':{'not a source':'Variant'}}
    assert p.put(path+'/nl',json=invalid).status_code==422
    assert p.put(path+'/nl',json=edit).status_code==200
    assert p.put(path+'/fr',json=edit).status_code==409
    assert p.put(path+'/zz',json=edit).status_code==422
    # Older task options writes must not erase the manually authored data.
    assert p.put(opts,json={'steps':['Original step'],'during_stay':True}).status_code==200
    assert p.get(path).json()['variants']['nl']['title']=='Nederlandse taak'
    with child('Casey') as c:
        assert not items(c)
        assert c.get(path).status_code==403
        assert c.put(path+'/nl',json=edit).status_code==403
    device=pair(p,uid,monkeypatch)
    row=items(device)[0];oid=row['id'];assert row['title']==body['title'] and row['description']==body['description']
    model=json.loads(row['catalog_snapshot']);assert model['manual_text']['nl']=={k:v for k,v in edit.items() if k!='revision'}
    assert device.put('/api/preferences',json={'language':'nl'}).status_code==200
    pending=next(x for x in window(device)['tasks'] if x['id']==oid)
    assert pending['description']==body['description'] and json.loads(pending['catalog_snapshot'])==model
    assert pending['steps']==[{'step':'Original step','done':False}]
    r=device.post(BASE+'/replay-safe-v1',json={'ops':[{'id':'manual-text-step-001','grant':pending['checklist_grant'],'steps':[True],'finish':True}]})
    assert r.status_code==200,r.text
    assert r.json()[0]['status']=='applied'
    done=items(device)[0];assert done['completed_at'] and done['id']==oid
    current=p.get(path).json()
    assert p.put(path+'/nl',json={'revision':current['revision'],'title':'Nieuwe tekst'}).status_code==200
    historical=items(device)[0]
    assert historical['id']==oid and json.loads(historical['catalog_snapshot'])==model
    assert historical['title']==body['title']
    assert device.get(f'/api/family/steps/{oid}').json()==[{'step':'Original step','done':True}]


def test_variants_follow_source_and_pruning_preserves_identity(clients):
    p=clients;uid=create_child(p,'Alex');tid,body=make_task(p,[uid],title='Original')
    path=f'/api/family/task-text/{tid}';state=p.get(path).json()
    assert p.put(path+'/fr',json={'revision':state['revision'],'title':'Traduction'}).status_code==200
    row=items(p)[0];oid=row['id'];saved=row['catalog_snapshot']
    projected={'role':'child','tasks':[{'id':oid,'title':'Original','description':'Original details','catalog_snapshot':saved,'grant':'unchanged'}]}
    task_text.trim_window(projected)
    assert projected['manual_text_limited'] and projected['tasks']==[{'id':oid,'title':'Original','description':'Original details','catalog_snapshot':None,'grant':'unchanged'}]
    old=p.get(path).json()
    assert p.put(f'/api/tasks/{tid}',json={**body,'title':'Changed source'}).status_code==200
    assert items(p)[0]['catalog_snapshot'] is None
    assert p.get(path).json()['variants']['fr']['title']=='Traduction'
    assert p.put(path+'/fr',json={'revision':old['revision'],'title':'Wrong source'}).status_code==409
    fresh=p.get(path).json();assert p.put(path+'/fr',json={'revision':fresh['revision'],'title':'Nouvelle traduction'}).status_code==200
    assert items(p)[0]['id']==oid and json.loads(items(p)[0]['catalog_snapshot'])['manual_text']['fr']['title']=='Nouvelle traduction'
    # No partial write on a bounded aggregate, even with multi-byte Unicode.
    fresh=p.get(path).json();response=p.put(path+'/de',json={'revision':fresh['revision'],'description':'😀'*1000,'title':'😀'*120})
    assert response.status_code==413 and p.get(path).json()==fresh


def test_parameterized_snooze_matches_all_existing_locales():
    for lang in LANGUAGES:
        assert number_message(lang,'push_snooze_minutes',10)==message(lang,'push_snooze_10')
        assert '5' in number_message(lang,'push_snooze_minutes',5)
    assert number_message('zz','push_snooze_minutes',10)=='In 10 min'


def test_template_copies_manual_variants_and_steps_without_source_bindings(clients):
    from kidontrack import db, family
    p=clients;first=create_child(p,'Alex');second=create_child(p,'Casey')
    tid,body=make_task(p,[first],title='Pack bag',description='Original instructions')
    options=f'/api/family/task-options/{tid}';path=f'/api/family/task-text/{tid}'
    assert p.put(options,json={'steps':['Bottle'],'during_stay':True}).status_code==200
    before=p.get(path).json()
    assert p.put(path+'/nl',json={'revision':before['revision'],'title':'Tas inpakken','description':'Uitleg','steps':{'Bottle':'Fles'}}).status_code==200
    source=p.get(path).json()
    template=p.post('/api/family/templates',json={'name':'Packing routine','task_ids':[tid]})
    assert template.status_code==200,template.text
    template_id=template.json()['id']
    # The template is a snapshot, not an alias of the live source task.
    assert p.put(path+'/nl',json={'revision':source['revision'],'title':'New label'}).status_code==200
    with child('Alex') as device:
        oid=items(device)[0]['id']
        assert device.put(f'/api/family/steps/{oid}',json={'step':'Bottle','done':True}).status_code==200
        assert device.put(f'/api/occurrences/{oid}',json={'completed':True}).status_code==200
        assert device.post(f'/api/family/templates/{template_id}/apply',json={'child_ids':[second],'start':db.today()}).status_code==403
    response=p.post(f'/api/family/templates/{template_id}/apply',json={'child_ids':[second],'start':db.today()})
    assert response.status_code==200,response.text
    with child('Casey') as device:
        row=items(device)[0]
        assert row['task_id']!=tid and row['id']!=oid and not row['completed_at']
        assert json.loads(row['catalog_snapshot'])['manual_text']['nl']=={'title':'Tas inpakken','description':'Uitleg','steps':{'Bottle':'Fles'}}
        assert device.get(f'/api/family/steps/{row["id"]}').json()==[{'step':'Bottle','done':False}]
        assert device.get(f'/api/family/steps/{oid}').status_code==403
    with db.tx() as c:
        copied=family.opts(c,'task_options','task_id',row['task_id'])
        assert set(copied)=={'steps',task_text.KEY}
        assert not c.execute('SELECT 1 FROM task_context WHERE task_id=?',(row['task_id'],)).fetchone()
    # All historical templates remain applicable with their original defaults.
    with db.tx(True) as c:
        legacy=json.loads(c.execute('SELECT data FROM templates WHERE id=?',(template_id,)).fetchone()[0]);legacy[0].pop('text_options')
        legacy_id=c.execute('INSERT INTO templates(name,data) VALUES(?,?)',('Legacy',json.dumps(legacy))).lastrowid
    assert p.post(f'/api/family/templates/{legacy_id}/apply',json={'child_ids':[second],'start':db.today()}).status_code==200
    with child('Casey') as device:
        rows=items(device)
        assert len(rows)==2
        old=next(x for x in rows if x['task_id']!=row['task_id'])
        assert old['catalog_snapshot'] is None
        assert device.get(f'/api/family/steps/{old["id"]}').json()==[]
