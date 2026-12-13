"""Bounded CI load profile; no real accounts, push subscriptions or external calls."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import date,timedelta
from http.cookiejar import CookieJar
import json
import math
from pathlib import Path
import subprocess
import threading
import time
from urllib.parse import urlencode
from urllib.request import build_opener,HTTPCookieProcessor,Request,ProxyHandler

def docker(*args):
    return subprocess.check_output(['docker',*args],text=True,timeout=20).strip()

def mib(value):
    value=value.strip().split('/')[0].strip()
    for unit,mult in [('GiB',1024),('MiB',1),('KiB',1/1024),('B',1/1048576)]:
        if value.endswith(unit):return float(value[:-len(unit)])*mult
    raise ValueError(value)

class Session:
    def __init__(self,url):
        self.url=url.rstrip('/')
        self.opener=build_opener(ProxyHandler({}),HTTPCookieProcessor(CookieJar()))
        self.latencies=[]
    def api(self,path,method='GET',body=None):
        headers={'X-KidOnTrack':'1'}
        payload=None
        if body is not None:
            payload=json.dumps(body).encode()
            headers['Content-Type']='application/json'
        start=time.monotonic()
        with self.opener.open(Request(self.url+path,data=payload,method=method,headers=headers),timeout=45) as r:
            out=json.load(r)
        self.latencies.append((time.monotonic()-start)*1000)
        return out
    def login(self,username,password):
        return self.api('/api/login','POST',{'username':username,'password':password})

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--container',required=True)
    parser.add_argument('--url',required=True)
    parser.add_argument('--report',type=Path,required=True)
    args=parser.parse_args()
    seed="""from kidontrack import db
with db.tx(True) as c:
    assert not c.execute('SELECT 1 FROM users').fetchone()
    c.execute("INSERT INTO users(username,name,role,password_hash,created_at) VALUES('load-parent','Synthetic parent','parent',?,?)",(db.hash_password('synthetic-load-parent'),db.now()))
"""
    docker('exec',args.container,'python','-c',seed)
    parent=Session(args.url)
    parent.login('load-parent','synthetic-load-parent')
    today=date.fromisoformat(parent.api('/api/me')['today'])
    routine=parent.api('/api/routines')[0]['id']
    children=[]
    for n in range(10):
        name=f'load-child-{n}'
        uid=parent.api('/api/users','POST',{'username':name,'name':f'Child {n}','password':'synthetic-load-child'})['id']
        homes=[parent.api('/api/planner/homes','POST',{'child_id':uid,'name':f'Home {h}'})['id'] for h in ('A','B')]
        for i,h in enumerate(homes):
            parent.api('/api/planner/custody','POST',{'child_id':uid,'home_id':h,'repeat':{'start':str(today+timedelta(days=i*7)),'frequency':'weekly','interval':2},'end_day_offset':7})
        for i in range(5):
            parent.api('/api/planner/series','POST',{'child_id':uid,'kind':'school','title':f'Course {i}','repeat':{'start':str(today),'frequency':'weekly','weekdays':[0,1,2,3,4]},'start_time':f'{8+i:02}:00','end_time':f'{8+i:02}:45','end_day_offset':0,'material':['Book','Pen']})
        for i in range(8):
            task=parent.api('/api/tasks','POST',{'routine_id':routine,'title':f'Task {i}','start_date':str(today),'due_time':f'{16+i%4:02}:00','user_ids':[uid]})['id']
            if i==0:parent.api(f'/api/family/task-options/{task}','PUT',{'once_per_custody':True})
        children.append((uid,name))
    samples=[];errors=[];stop=threading.Event()
    def sample():
        while not stop.is_set():
            try:
                raw=json.loads(docker('stats','--no-stream','--format','{{json .}}',args.container))
                samples.append({'memory_mib':mib(raw['MemUsage']),'cpu_percent':float(raw['CPUPerc'].rstrip('%'))})
            except Exception as e:
                errors.append(str(e));return
    monitor=threading.Thread(target=sample,daemon=True);monitor.start()
    start=time.monotonic()
    toggle_barrier=threading.Barrier(len(children))
    def child_flow(data):
        uid,name=data
        c=Session(args.url);c.login(name,'synthetic-load-child')
        q=urlencode({'child_id':uid,'first':str(today),'last':str(today+timedelta(days=6))})
        for iteration in range(8):
            items=c.api('/api/occurrences')['items']
            assert items and all(any(member['id']==uid for member in row['members']) for row in items)
            if iteration==0:
                occurrence=items[0]['id']
                c.api('/api/occurrences/'+str(occurrence),'PUT',{'completed':True})
            if iteration>0:
                assert any(row['id']==occurrence and row['completed_by']==uid for row in items)
            # Preserve the original custody completion witness; independently
            # exercise ordinary completion/undo simultaneously on ten devices.
            ordinary=next(row for row in items if row['title']=='Task 1')
            completed=ordinary['completed_by'] is None
            toggle_barrier.wait(timeout=45)
            c.api('/api/occurrences/'+str(ordinary['id']),'PUT',{'completed':completed})
            updated=next(row for row in c.api('/api/occurrences')['items'] if row['id']==ordinary['id'])
            assert updated['completed_by']==(uid if completed else None)
            assert c.api('/api/planner/agenda?'+q)['events']
            c.api('/api/family/tomorrow?child_id='+str(uid))
        return c.latencies
    def parent_flow():
        p=Session(args.url);p.login('load-parent','synthetic-load-parent')
        q=urlencode({'first':str(today),'last':str(today+timedelta(days=30))})
        for size in (1, 2, 4, 5, 10):
            selected=[uid for uid,_ in children[:size]]
            query=q+'&'+urlencode({'child_ids':','.join(map(str,selected))})
            overlay=p.api('/api/family/agenda-overlay?'+query)
            assert {row['child_id'] for row in overlay}==set(selected)
            assert all(row['events'] for row in overlay)
            p.api('/api/occurrences')
        # Full 90-day family agenda is a separate endpoint, not an expanded
        # 31-day compact overlay. Validate scope and exact child identities.
        full=urlencode({'first':str(today),'last':str(today+timedelta(days=89))})
        families=p.api('/api/family/agenda?'+full)
        assert {row['child_id'] for row in families}=={uid for uid,_ in children}
        assert all(row['events'] for row in families)
        return p.latencies
    try:
        with ThreadPoolExecutor(max_workers=11) as pool:
            jobs=[pool.submit(child_flow,c) for c in children]+[pool.submit(parent_flow)]
            latencies=sorted(x for job in jobs for x in job.result())
    finally:
        stop.set();monitor.join(timeout=25)
    assert samples and not errors,errors
    result={'scenario':'10 synthetic children, 2 alternating households each, 80 tasks, 50 school series, 11 concurrent devices, synchronized ordinary completion/undo, overlay 1/2/4/5/10 and 90-day full agenda',
            'requests':len(latencies),'elapsed_seconds':round(time.monotonic()-start,2),
            'p50_ms':round(latencies[len(latencies)//2],2),
            'p95_ms':round(latencies[math.ceil(len(latencies)*.95)-1],2),
            'max_ms':round(latencies[-1],2),
            'peak_sampled_memory_mib':round(max(s['memory_mib'] for s in samples),2),
            'peak_sampled_cpu_percent':round(max(s['cpu_percent'] for s in samples),2),
            'samples':samples,'limit_mib':256,'hardware':'modern GitHub runner, not Synology Atom'}
    args.report.parent.mkdir(parents=True,exist_ok=True)
    args.report.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k!='samples'},indent=2))
    assert result['peak_sampled_memory_mib']<256
    assert parent.api('/api/health')['status']=='ok'

if __name__=='__main__':main()
