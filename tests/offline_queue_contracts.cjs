'use strict';
// State-transition contracts with storage/HTTP doubles; not a browser or API test.
const fs=require('node:fs');
const path=require('node:path');
const src=name=>fs.readFileSync(path.join(__dirname,'../kidontrack/static/',name),'utf8');
const assert=(condition,message)=>{if(!condition)throw Error(message)};
async function rejects(fn,message){
    let rejected=false;try{await fn()}catch{rejected=true}
    assert(rejected,message);
}
async function legacy(){
    const source=src('extended.js');
    const code=source.slice(source.indexOf('function clearLegacyOffline(){'),source.indexOf('function offlineView(){'))+
        source.slice(source.indexOf('let legacySyncing=false;'),source.indexOf('function applyOptions(v)'));
    const user={id:1,role:'child'};
    let raw=null,otherWrite=null,failStorage=false,reply=null,current=null;
    const env={localStorage:{getItem:()=>raw,setItem:(k,v)=>{if(failStorage)throw Error('quota');raw=v},removeItem:()=>{raw=null}},
        OfflineWindow:{get:()=>current,fresh:()=>true},me:user,paired:true,
        fam:async()=>{if(otherWrite!==null)raw=otherWrite;return reply},
        F:k=>k,esc:String,fmt:String,OFFLINE_WINDOW_NOTICE:{en:{conflict:'Conflict',dismiss:'Dismiss'}},language:'en'};
    const L=new Function('env',"const {localStorage,OfflineWindow,fam,F,esc,fmt,OFFLINE_WINDOW_NOTICE,language}=env;let {me,paired}=env,offlineMode=false;const OFF='kot-offline-v2', OFFLINE_TTL=86400000;\n"+code+"\nreturn {snapshot,legacyRecord,syncOffline,retireLegacy,checkedLegacyReceipts,ensureLegacyAccount,legacyNotice,dismissLegacyConflicts};")(env);
    const a={id:'operation-a',occurrence:1,expected:null,expected_revision:'x',completed:true};
    const b={id:'operation-b',occurrence:2,expected:null,expected_revision:'y',completed:true};
    const original={saved:Date.now()-9*86400000,user,day:'2026-11-23',days:7,items:[{id:1,title:'First'},{id:2,title:'Second'}],agenda:[],material:[],queue:[a,b]};
    raw=JSON.stringify(original);
    assert(L.snapshot()===null&&L.legacyRecord().value.queue.length===2,'expired display hidden, queue retained');
    reply=[{id:a.id,status:'applied'}];await rejects(()=>L.syncOffline(),'partial reply');
    assert(raw===JSON.stringify(original),'partial reply must not mutate queue');
    reply=[{id:a.id,status:'applied'},{id:a.id,status:'conflict'}];await rejects(()=>L.syncOffline(),'duplicate reply');
    assert(raw===JSON.stringify(original),'duplicate reply must not mutate queue');
    reply=[{id:a.id,status:'applied'},{id:b.id,status:'conflict'}];failStorage=true;
    await rejects(()=>L.syncOffline(),'quota failure');
    assert(raw===JSON.stringify(original),'quota failure must preserve queue');failStorage=false;
    otherWrite=JSON.stringify({...original,queue:[a,b,{...b,id:'third'}]});
    await L.syncOffline();assert(raw===otherWrite,'competing write preserved');otherWrite=null;
    raw=JSON.stringify(original);await L.syncOffline();
    assert(L.legacyRecord().value.queue.length===0&&L.legacyRecord().value.legacy_conflicts[0].title==='Second','conflict retained');
    current={user,window:{}};L.retireLegacy(user);assert(raw!==null,'unreviewed conflict retained');
    assert(L.legacyNotice().includes('Second'),'persistent notice');
    L.dismissLegacyConflicts();assert(raw===null,'retirement after review');
    raw=JSON.stringify(original);L.ensureLegacyAccount({id:2,role:'child'},true);assert(raw===null,'other account clears legacy');
}
async function readiness(){
    const source=src('offline-window.js');
    const today=new Date().toISOString().slice(0,10),last=new Date(Date.now()+29*86400000).toISOString().slice(0,10);
    const tomorrow=new Date(Date.now()+86400000).toISOString().slice(0,10),user={id:1,role:'child'};
    const initial={window:{protocol:1,user_id:1,role:'child',timezone:'UTC',first:today,last,
        issued_at:new Date(Date.now()-1000).toISOString(),expires_at:new Date(Date.now()+30*86400000).toISOString(),
        personal_routines:[{id:1,name:'Evening',personal_grant:'personal-create',personal_complete_grant:'personal-finish'}],
        tasks:[{id:17,day:today,title:'Task',completed_at:new Date().toISOString(),completed_by:1,
            steps:[{step:'Pencil',done:true}],undo_grant:'undo-grant'}],events:[{id:3,day:tomorrow,title:'Trip',material:[],readiness:[
            {anchor:'preparation',day:today,ready:false,grant:'prep-grant'},
            {anchor:'departure',day:tomorrow,ready:false,grant:'go-grant'}]}],rewards:[]},
        user,queue:[],conflicts:[],generation:'gen'};
    const begin=source.indexOf('    async function read(){'),end=source.indexOf('    function ensureAccount(',begin);
    assert(begin>=0&&end>=0,'adapter boundaries');
    const code=source.slice(0,begin)+
        "    async function read(){return structuredClone(initial);}\n"+
        "    async function edit(transform,expected=generation){if(expected!==generation)throw Error('generation');state=transform(initial);if(state)state={...state,generation,local_revision:revision(initial)+1};initial=structuredClone(state);return state;}\n"+
        "    async function reloadState(){state=structuredClone(initial);}\n"+
        "    async function load(){generation='gen';await reloadState();}\n"+source.slice(end);
    let seq=0,resolveSend=null,sentPayload=null;
    const env={initial,structuredClone:x=>JSON.parse(JSON.stringify(x)),window:{addEventListener(){}},
        document:{addEventListener(){},hidden:false},setInterval(){},localStorage:{getItem(){return 'gen'},setItem(){}},
        crypto:{randomUUID(){return 'operation-'+String(++seq).padStart(6,'0')}},paired:true,me:user,offlineMode:false,
        tab:'today',modal:{open:false},dayPlus:(d,n)=>new Date(Date.parse(d)+n*86400000).toISOString().slice(0,10),
        api:async(p,m,payload)=>{if(p!=='/offline/v1/replay')throw Error('Unexpected API');sentPayload=payload;return new Promise(resolve=>{resolveSend=resolve})},
        toast(){},F:x=>x};
    const O=new Function('env',"let {initial}=env;const {structuredClone,window,document,setInterval,localStorage,crypto,paired,me,offlineMode,tab,modal,dayPlus,api,toast,F}=env;\n"+code+"\nreturn OfflineWindow;")(env);
    await O.load();
    const event=O.get().window.events[0];
    await rejects(()=>O.confirmReady(event,event.readiness[1]),'future anchor refused');
    await O.confirmReady(event,event.readiness[0]);assert(O.get().queue[0].ready_anchor==='preparation','queued preparation');
    await O.confirmReady(event,event.readiness[0]);assert(O.get().queue.length===0,'cancel unsent');
    await O.confirmReady(event,event.readiness[0]);
    const send=O.flush(user);
    for(let i=0;i<100&&!resolveSend;i++)await Promise.resolve();
    assert(resolveSend,'send started');
    assert(O.get().queue[0].sent===true,'sent flag');
    assert(Object.keys(sentPayload.ops[0]).sort().join()==='grant,id','only signed grant transmitted');
    await rejects(()=>O.confirmReady(event,event.readiness[0]),'inflight immutable');
    resolveSend([{id:sentPayload.ops[0].id,status:'applied'}]);await send;
    const states=O.get().window.events[0].readiness;
    assert(O.get().queue.length===0&&states[0].ready&&states[0].grant===null&&!states[1].ready,'independent readiness receipt');
    const task=O.get().window.tasks[0];
    await rejects(()=>O.complete({...task,undo_grant:'stale'},false),'stale undo refused');
    await O.complete(task,false);
    assert(O.get().queue[0].undo===true,'undo queued');
    await O.complete(task,true);
    assert(O.get().queue.length===0,'cancel unsent undo');
    await O.complete(task,false);
    resolveSend=null;
    const undoSend=O.flush(user);
    for(let i=0;i<100&&!resolveSend;i++)await Promise.resolve();
    assert(resolveSend&&O.get().queue[0].sent===true,'undo transmission recorded');
    assert(Object.keys(sentPayload.ops[0]).sort().join()==='grant,id','undo only transmits signed grant');
    await rejects(()=>O.complete(task,true),'inflight undo immutable');
    resolveSend([{id:sentPayload.ops[0].id,status:'applied'}]);await undoSend;
    const reopened=O.get().window.tasks[0];
    assert(O.get().queue.length===0&&!reopened.completed_at&&!reopened.completed_by&&!reopened.undo_grant
        &&reopened.steps[0].done&&O.get().needsRefresh,'undo receipt preserves steps and requires refresh');
    await rejects(()=>O.complete(reopened,true),'fresh grant required before another completion');
    const routine=O.get().window.personal_routines[0];
    await O.addPersonal(routine,{title:'New task',day:today,due_time:null});
    const personal=O.get().queue[0];
    await O.completePersonal(personal.id,true);
    assert(O.get().queue[0].finish&&O.get().queue[0].grant==='personal-finish','local personal completion');
    await O.completePersonal(personal.id,false);
    assert(!Object.hasOwn(O.get().queue[0],'finish')&&O.get().queue[0].grant==='personal-create','local personal undo');
    await O.completePersonal(personal.id,true);
    resolveSend=null;
    const personalSend=O.flush(user);
    for(let i=0;i<100&&!resolveSend;i++)await Promise.resolve();
    assert(resolveSend&&sentPayload.ops[0].finish===true&&sentPayload.ops[0].personal.title==='New task','atomic personal payload');
    await rejects(()=>O.completePersonal(personal.id,false),'inflight personal immutable');
    resolveSend([{id:personal.id,status:'upgrade_required'}]);await personalSend;
    assert(O.get().queue.length===1&&O.get().queue[0].finish===true,'upgrade retains finish');
    resolveSend=null;
    const retry=O.flush(user);
    for(let i=0;i<100&&!resolveSend;i++)await Promise.resolve();
    assert(resolveSend&&sentPayload.ops[0].id===personal.id&&sentPayload.ops[0].finish===true,'retry preserves personal payload');
    resolveSend([{id:personal.id,status:'applied'}]);await retry;
    assert(O.get().queue.length===0&&O.get().needsRefresh,'personal receipt');
    await O.rememberWeather(user,today,{temperature:6,icon:'rain',fetched:Date.now()/1000,stale:false,lat:50,lon:4,label:'private'});
    assert(O.get().weather.temperature===6&&!Object.hasOwn(O.get().weather,'lat')&&!Object.hasOwn(O.get().weather,'label'),'minimized weather');
    await O.rememberWeather(user,today,null);assert(O.get().weather===null,'weather cleared');
}
async function run(){await legacy();await readiness();console.log('Offline legacy queue, readiness, undo, personal completion and weather contracts: PASS')}
run().catch(error=>{console.error(error);process.exitCode=1});
