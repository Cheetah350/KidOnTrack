"""Security and query-count regression tests, entirely synthetic and local."""
import base64
import io
import zipfile
from datetime import date,timedelta
from xml.etree import ElementTree as ET
import pytest
from kidontrack import app,db,family,planner
from test_app import clients,create_child,make_task,items,child

def archive(parts):
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,'w',compression=zipfile.ZIP_DEFLATED) as z:
        for name,value in parts:z.writestr(name,value)
    return buf.getvalue()

@pytest.mark.parametrize('encoding',['utf-8','utf-16','utf-16-le','utf-16-be'])
def test_xml_doctype_forbidden_even_with_alternate_encoding(encoding):
    doc='<?xml version="1.0"?><!DOCTYPE document [<!ENTITY x "synthetic-expansion">]><document>&x;</document>'
    raw=archive([('word/document.xml',doc.encode(encoding))])
    z,read=family.zip_xml(raw)
    try:
        with pytest.raises((ValueError,ET.ParseError)):
            read('word/document.xml')
    finally:z.close()

def test_utf16_document_without_entities_supported():
    xml='<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:p><w:r><w:t>École</w:t></w:r></w:p></w:document>'
    assert family.extract_text(archive([('word/document.xml',xml.encode('utf-16'))]),'docx')=='École'

def test_duplicate_zip_member_rejected():
    with pytest.warns(UserWarning):
        raw=archive([('word/document.xml','<a/>'),('word/document.xml','<b/>')])
    with pytest.raises(ValueError):family.zip_xml(raw)

def test_repeated_shared_string_output_is_bounded():
    ns='http://schemas.openxmlformats.org/spreadsheetml/2006/main'
    shared=f'<sst xmlns="{ns}"><si><t>'+('x'*20000)+'</t></si></sst>'
    sheet=f'<worksheet xmlns="{ns}"><sheetData><row>'+''.join(f'<c r="{chr(65+i)}1" t="s"><v>0</v></c>' for i in range(26))+'</row></sheetData></worksheet>'
    raw=archive([('xl/sharedStrings.xml',shared),('xl/worksheets/sheet1.xml',sheet)])
    with pytest.raises(ValueError):family.extract_text(raw,'xlsx')

def test_import_busy_and_recovery(clients):
    p=clients;uid=create_child(p,'Alex')
    payload={'child_id':uid,'format':'text','content':base64.b64encode(b'title,date,start,end\nMath,2027-01-01,08:00,09:00').decode()}
    assert family.IMPORT_LOCK.acquire(blocking=False)
    try:assert p.post('/api/family/import/preview',json=payload).status_code==503
    finally:family.IMPORT_LOCK.release()
    invalid={**payload,'content':'not valid base64'}
    assert p.post('/api/family/import/preview',json=invalid).status_code==400
    assert p.post('/api/family/import/preview',json=payload).status_code==200
    assert child('Alex').post('/api/family/import/preview',json=payload).status_code==403

def test_no_body_methods_and_invalid_origin_config(clients,monkeypatch):
    p=clients
    for verb in ('GET','DELETE','HEAD','OPTIONS'):
        assert p.request(verb,'/api/health',headers={'Transfer-Encoding':'chunked'}).status_code==411
        assert p.request(verb,'/api/health',content=b'ignored').status_code==400
    monkeypatch.setattr(app,'SECURE',True)
    for origin in ('https://[broken','https://example.invalid:99999','https://example.invalid:0'):
        monkeypatch.setenv('MYROUTINE_ORIGIN',origin)
        assert p.get('/api/config').json()['pairing_enabled'] is False

def test_agenda_query_count_bounded_by_series_not_days(clients):
    p=clients;uid=create_child(p,'Alex')
    first=date.fromisoformat(db.today())
    last=first+timedelta(days=89)
    body={'child_id':uid,'title':'Daily synthetic lesson','kind':'school',
          'repeat':{'start':str(first),'frequency':'daily'},
          'start_time':'09:00','end_time':'10:00','end_day_offset':0}
    eid=p.post('/api/planner/series',json=body).json()['id']
    assert p.put('/api/family/event-options/'+str(eid),json={'subject':'Math'}).status_code==200
    assert p.put('/api/family/subject-material',json={'child_id':uid,'subject':'Math','items':['Book']}).status_code==200
    checked_days={first,first+timedelta(days=31),last}
    with db.tx(True) as c:
        c.executemany('INSERT INTO packing_checks VALUES(?,?,?,1)',[(eid,str(day),'Book') for day in checked_days])
    statements=[]
    with db.tx() as c:
        c.set_trace_callback(statements.append)
        agenda=planner.agenda(c,uid,first,last)
    assert len(agenda['events'])==90
    assert all(row['material']==[{'name':'Book','checked':date.fromisoformat(row['day']) in checked_days}] for row in agenda['events'])
    counts={key:sum(key in sql.lower() for sql in statements) for key in ('from custody r join homes','from event_options','from subject_material','from packing_checks')}
    assert {k:v for k,v in counts.items() if k!='from packing_checks'}=={'from custody r join homes':1,'from event_options':1,'from subject_material':1},counts
    assert 3<=counts['from packing_checks']<=4,counts
    print('Agenda SQL regression:',len(statements),'statements;',counts)

def test_ordinary_events_do_not_get_decoded_for_task_permission(clients,monkeypatch):
    p=clients;uid=create_child(p,'Alex');d=date.fromisoformat(db.today())
    for i in range(20):
        event=planner.Event(child_id=uid,title=f'Fixture {i}',repeat={'start':d},start_time='09:00',end_time='10:00',end_day_offset=0)
        with db.tx(True) as c:c.execute('INSERT INTO events(child_id,data) VALUES(?,?)',(uid,event.model_dump_json()))
    tid,_=make_task(p,[uid])
    with db.tx() as c:
        t=c.execute('SELECT t.*,r.start_time FROM tasks t JOIN routines r ON r.id=t.routine_id WHERE t.id=?',(tid,)).fetchone()
        def unexpected(*args,**kwargs):raise AssertionError('Ordinary event parsed during permission check')
        monkeypatch.setattr(planner.Event,'model_validate_json',unexpected)
        assert family.task_permitted(c,t,uid,d)


@pytest.mark.parametrize('bad_pair',[
    ('users','id'),
    ('user_options','event_id'),
    ('user_options; DROP TABLE users; --','user_id'),
    ('task_options','task_id OR 1=1'),
])
def test_option_helpers_reject_unapproved_identifiers(clients,bad_pair):
    with db.tx(True) as c:
        before=c.execute('SELECT count(*) FROM users').fetchone()[0]
        with pytest.raises(KeyError):family.opts(c,*bad_pair,1)
        with pytest.raises(KeyError):family.store(c,*bad_pair,1,{'value':'fixture'})
        assert c.execute('SELECT count(*) FROM users').fetchone()[0]==before

def test_option_values_remain_data_and_three_stores_roundtrip(clients):
    p=clients;uid=create_child(p,'Alex')
    tid,_=make_task(p,[uid])
    eid=p.post('/api/planner/series',json={'child_id':uid,'title':'Fixture','repeat':{'start':db.today()},'start_time':'09:00','end_time':'10:00','end_day_offset':0}).json()['id']
    value={'fixture':"Quotes ' and ; -- stay data"}
    with db.tx(True) as c:
        for table,key,id in [('user_options','user_id',uid),('task_options','task_id',tid),('event_options','event_id',eid)]:
            assert family.opts(c,table,key,id)=={}
            family.store(c,table,key,id,value)
            assert family.opts(c,table,key,id)==value
            family.store(c,table,key,id,{'fixture':'updated'})
            assert family.opts(c,table,key,id)=={'fixture':'updated'}
            assert family.opts(c,table,key,"1 OR 1=1")=={}

@pytest.mark.parametrize('encoding',['utf-8','utf-16'])
@pytest.mark.parametrize('declaration',[
    '<!DOCTYPE document>',
    '<!DOCTYPE document SYSTEM "https://example.invalid/fixture.dtd">',
    '<!DOCTYPE document [<!ENTITY x SYSTEM "file:///nonexistent-fixture">]>',
])
def test_import_rejects_all_dtds_without_disclosing_details(clients,encoding,declaration):
    p=clients;uid=create_child(p,'Alex')
    raw=archive([('word/document.xml',('<?xml version="1.0"?>'+declaration+'<document/>').encode(encoding))])
    response=p.post('/api/family/import/preview',json={'child_id':uid,'format':'docx','content':base64.b64encode(raw).decode()})
    assert response.status_code==400
    assert 'example.invalid' not in response.text and 'nonexistent-fixture' not in response.text

def test_routine_visibility_and_inactive_personal_task(clients):
    p=clients;uid=create_child(p,'Alex');alex=child('Alex')
    rid=p.post('/api/routines',json={'name':'Inactive synthetic routine','active':False}).json()['id']
    assert rid in [x['id'] for x in p.get('/api/routines').json()]
    assert rid not in [x['id'] for x in alex.get('/api/routines').json()]
    assert alex.post('/api/personal',json={'title':'Fixture','routine_id':rid,'day':db.today()}).status_code==400
    _,payload=make_task(p,[uid],routine_id=rid)
    assert payload['routine_id']==rid

def test_packing_no_query_for_empty_material_and_override_reorders(clients):
    p=clients;uid=create_child(p,'Alex');first=date.fromisoformat(db.today())
    body={'child_id':uid,'title':'Packing series','repeat':{'start':str(first),'frequency':'daily'},
          'start_time':'09:00','end_time':'10:00','end_day_offset':0,'material':['Book']}
    eid=p.post('/api/planner/series',json=body).json()['id']
    empty=p.post('/api/planner/series',json={**body,'title':'No material','material':[]}).json()['id']
    last=first+timedelta(days=70)
    from kidontrack import event_occurrences
    with db.tx(True) as c:
        _,state=event_occurrences.state(c,eid,first)
        replacement=planner.Event.model_validate({**state['event'],'material':['Pencil']})
        event_occurrences.change(c,eid,first,state['revision'],'edit',replacement)
        c.executemany('INSERT INTO packing_checks VALUES(?,?,?,1)',[(eid,str(first),'Pencil'),(eid,str(last),'Book')])
    with db.tx() as c:
        statements=[];c.set_trace_callback(statements.append)
        rows=planner.agenda(c,uid,first,last)['events']
    by={(x['id'],x['day']):x['material'] for x in rows}
    assert by[eid,str(first)]==[{'name':'Pencil','checked':True}]
    assert by[eid,str(last)]==[{'name':'Book','checked':True}]
    assert all(not x['material'] for x in rows if x['id']==empty)
    assert 3<=sum('from packing_checks' in x.lower() for x in statements)<=5

def test_push_opt_out_does_not_take_write_transaction(clients,monkeypatch):
    from kidontrack import reminders
    original=db.tx
    writes=[]
    def traced(write=False,**kw):
        writes.append(write)
        return original(write,**kw)
    monkeypatch.setattr(db,'tx',traced)
    reminders.tick()
    assert writes==[False]
