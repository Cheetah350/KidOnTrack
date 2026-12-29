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
    const source=src('extended.js'),windowSource=src('offline-window.js');
    const markup=windowSource.slice(windowSource.indexOf('const OFFLINE_WINDOW_NOTICE='),windowSource.indexOf('function bindConflictReview('));
    const code=markup+source.slice(source.indexOf('function clearLegacyOffline(){'),source.indexOf('function offlineView(){'))+
        source.slice(source.indexOf('let legacySyncing=false;'),source.indexOf('function applyOptions(v)'));
    const user={id:1,role:'child'};
    let raw=null,otherWrite=null,failStorage=false,reply=null,current=null;
    const env={localStorage:{getItem:k=>k==='kot-offline-v2'?raw:null,setItem:(k,v)=>{if(failStorage)throw Error('quota');raw=v},removeItem:()=>{raw=null}},
        OfflineWindow:{get:()=>current,fresh:()=>true,isLocked:()=>false},me:user,paired:true,
        fam:async()=>{if(otherWrite!==null)raw=otherWrite;return reply},
        F:k=>k,esc:String,fmt:String,language:'en'};
    const L=new Function('env',"const {localStorage,OfflineWindow,fam,F,esc,fmt,language}=env;let {me,paired}=env,offlineMode=false;const OFF='kot-offline-v2', OFFLINE_TTL=86400000;const apiGeneration=()=> 'gen';\n"+code+"\nreturn {snapshot,legacyRecord,syncOffline,retireLegacy,checkedLegacyReceipts,ensureLegacyAccount,legacyNotice,resolveLegacyConflict};")(env);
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
    const withTwo=L.legacyRecord().value;
    raw=JSON.stringify({...withTwo,legacy_conflicts:[...withTwo.legacy_conflicts,{id:'other',title:'Another',day:original.day}]});
    L.resolveLegacyConflict('not-present');assert(L.legacyRecord().value.legacy_conflicts.length===2,'unknown legacy id ignored');
    L.resolveLegacyConflict(b.id);assert(L.legacyRecord().value.legacy_conflicts.length===1&&L.legacyRecord().value.legacy_conflicts[0].id==='other','individual legacy review');
    L.resolveLegacyConflict('other');assert(raw===null,'retirement after review');
    raw=JSON.stringify(original);L.ensureLegacyAccount({id:2,role:'child'},true);assert(raw===null,'other account clears legacy');
}
async function readiness(){
    const source=src('offline-window.js');
    const today=new Date().toISOString().slice(0,10),last=new Date(Date.now()+29*86400000).toISOString().slice(0,10);
    const tomorrow=new Date(Date.now()+86400000).toISOString().slice(0,10),user={id:1,role:'child'};
    const initial={window:{protocol:1,user_id:1,role:'child',timezone:'UTC',first:today,last,
        issued_at:new Date(Date.now()-1000).toISOString(),expires_at:new Date(Date.now()+30*86400000).toISOString(),
        appearance:{palette:'ocean',sound:true,animations:false,large_text:true,encouragements:false},
        reward_projection:1,personal_routines:[{id:1,name:'Evening',personal_grant:'personal-create',personal_complete_grant:'personal-finish'}],
        tasks:[{id:20,day:today,title:'Custody',grant:'custody-a',custody_group:20,reward_counted:false,steps:[]},
            {id:21,day:tomorrow,title:'Custody',grant:'custody-b',custody_group:20,reward_counted:false,steps:[]},
            {id:22,day:tomorrow,title:'Different period',grant:'custody-c',custody_group:22,reward_counted:false,steps:[]},
            {id:23,day:today,title:'Rejected task',grant:'task-stale',steps:[],reward_counted:false},
            {id:17,day:today,title:'Task',completed_at:new Date().toISOString(),completed_by:1,
            steps:[{step:'Pencil',done:true}],undo_grant:'undo-grant',reward_counted:true}],events:[{id:3,day:tomorrow,title:'Trip',material:[],readiness:[
            {anchor:'preparation',day:today,ready:false,grant:'prep-grant'},
            {anchor:'departure',day:tomorrow,ready:false,grant:'go-grant'}]}],rewards:[{id:40,title:'Goal',target:2,progress:1,start_day:today,projected_request_grant:'reward-grant'}]},
        user,queue:[],conflicts:[],generation:'gen'};
    const begin=source.indexOf('    async function read(){'),end=source.indexOf('    function ensureAccount(',begin);
    assert(begin>=0&&end>=0,'adapter boundaries');
    const code=source.slice(0,begin)+
        "    async function read(){return structuredClone(initial);}\n"+
        "    async function edit(transform,expected=generation){if(expected!==generation)throw Error('generation');state=transform(initial);if(state)state={...state,generation,local_revision:revision(initial)+1};initial=structuredClone(state);return state;}\n"+
        "    async function reloadState(){state=structuredClone(initial);}\n"+
        "    async function load(){generation='gen';await reloadState();}\n"+source.slice(end);
    let seq=0,resolveSend=null,sentPayload=null,serverContract='safe-v1',failRoute=false,missingStatus=false,postCount=0,resolveWindow=null,ackCount=0;
    let scheduled=null;
    const env={initial,setTimeout(callback){scheduled=callback;return 1},clearTimeout(){scheduled=null},structuredClone:x=>JSON.parse(JSON.stringify(x)),window:{addEventListener(){}},
        document:{addEventListener(){},hidden:false},setInterval(){},localStorage:{getItem(){return 'gen'},setItem(){}},
        crypto:{randomUUID(){return 'operation-'+String(++seq).padStart(6,'0')}},paired:true,me:user,offlineMode:false,
        tab:'today',modal:{open:false},dayPlus:(d,n)=>new Date(Date.parse(d)+n*86400000).toISOString().slice(0,10),
        api:async(p,m,payload)=>{
            if(p==='/offline/v1/status'){
                if(missingStatus)throw Object.assign(Error('Missing status'),{status:404});
                return {replay_contract:serverContract};
            }
            if(p==='/offline/v1/window')return new Promise(resolve=>{resolveWindow=resolve});
            if(p==='/offline/v1/ack'){ackCount++;return {ok:true}}
            if(p!=='/offline/v1/replay-safe-v1')throw Error('Unexpected API: '+p);
            postCount++;sentPayload=payload;
            if(failRoute)throw Object.assign(Error('Downgraded'),{status:404});
            return new Promise(resolve=>{resolveSend=resolve});
        },
        retireLegacy(){},toast(){},F:x=>x};
    const O=new Function('env',"let {initial}=env;const {setTimeout,clearTimeout,structuredClone,window,document,setInterval,localStorage,crypto,paired,me,offlineMode,tab,modal,dayPlus,api,retireLegacy,toast,F}=env;\n"+code+"\nreturn OfflineWindow;")(env);
    await O.load();
    const baseLook=O.localPresentation(O.get());
    assert(baseLook.appearance.palette==='ocean'&&baseLook.appearance.large_text&&!baseLook.appearance.animations,'cached accessibility');
    await O.setPresentation({focus:true,appearance:{palette:'forest',sound:false,animations:true,large_text:false,encouragements:true},timerMinutes:10});
    assert(O.get().queue.length===0&&O.localPresentation(O.get()).focus,'presentation creates no replay');
    await O.load();
    const local=O.localPresentation(O.get());
    assert(local.appearance.palette==='forest'&&local.timer>Date.now()&&local.focus,'local presentation survives reload');
    assert(O.focusItems([{id:1},{id:2},{id:3}],x=>x.id===1,true)[0].id===2,'focus skips completed');
    assert(O.focusItems([{id:1}],()=>true,true).length===0,'all done focus');
    await rejects(()=>O.setPresentation({timerMinutes:121}),'invalid timer rejected');
    await rejects(()=>O.setPresentation({appearance:{palette:'<script>'}}),'invalid palette rejected');
    await O.setPresentation({appearance:null,timerMinutes:0});
    assert(O.localPresentation(O.get()).appearance.palette==='ocean'&&!O.localPresentation(O.get()).timer,'reset only local preference');
    const spring=Date.parse('2026-03-29T00:00:00Z');
    assert(O.nativeExpiry('Europe/Brussels','2026-03-29',Infinity,spring)===Date.parse('2026-03-29T22:00:00Z'),'DST spring day end');
    const fall=Date.parse('2026-10-25T01:00:00Z');
    assert(O.nativeExpiry('Europe/Brussels','2026-10-25',Infinity,fall)===Date.parse('2026-10-25T23:00:00Z'),'DST autumn day end');
    const limit=fall+60000;
    assert(O.nativeExpiry('Europe/Brussels','2026-10-25',limit,fall)===limit,'offline expiry limits summary');
    assert(O.nativeExpiry('Europe/Brussels','2026-10-24',Infinity,fall)===0,'wrong civil day cannot display');
    assert(O.nativeExpiry(undefined,'2026-10-25',Infinity,fall)===0,'missing household timezone fails closed');
    assert(O.nativePayload(1,2,fall+3*86400000,'fr','Europe/Brussels','2026-10-25',limit,fall).next===0,'distant next event does not invalidate task summary');
    assert(O.nativePayload(1,2,0,'fr','Europe/Brussels','2026-10-25',fall,fall).type==='clear','expired window clears native');
    // A window covers 30 civil planning days, not a 31st day merely because
    // its signed elapsed-time authorization still has a few hours remaining.
    const rolling={timezone:'Europe/Brussels',first:'2026-03-28',last:'2026-04-26',
        issued_at:'2026-03-28T12:00:00Z',expires_at:'2026-04-27T12:00:00Z'};
    for(const stamp of ['2026-03-28T12:00:00Z','2026-03-29T12:00:00Z','2026-04-04T12:00:00Z','2026-04-26T21:59:59Z'])
        assert(O.fresh(rolling,Date.parse(stamp)),'civil rolling window remains fresh '+stamp);
    for(const stamp of ['2026-03-28T11:59:59Z','2026-04-26T22:00:00Z','2026-04-27T12:00:00Z'])
        assert(!O.fresh(rolling,Date.parse(stamp)),'civil rolling window rejects '+stamp);
    assert(!O.fresh({...rolling,expires_at:'2026-04-26T12:00:00Z'},Date.parse('2026-04-26T12:00:00Z')),'exact expiry inside final civil day');
    const event=O.get().window.events[0];
    await rejects(()=>O.confirmReady(event,event.readiness[1]),'future anchor refused');
    await O.confirmReady(event,event.readiness[0]);assert(O.get().queue[0].ready_anchor==='preparation','queued preparation');
    const readyId=O.get().queue[0].id;
    await O.confirmReady(event,event.readiness[0],null);
    assert(O.get().queue[0]?.id===readyId,'duplicate preparation intent must not cancel an unsent change');
    await O.confirmReady(event,event.readiness[0]);assert(O.get().queue.length===0,'cancel unsent');
    await O.confirmReady(event,event.readiness[0],readyId);
    assert(O.get().queue.length===0,'duplicate cancellation must not re-enqueue');
    await O.confirmReady(event,event.readiness[0]);
    const originalOp=O.get().queue[0];
    await O.confirmReady(event,event.readiness[0],readyId);
    assert(O.get().queue[0]?.id===originalOp.id&&originalOp.id!==readyId,'late cancellation must not touch a replacement');
    serverContract=undefined;
    assert(await O.flush(user)===false&&postCount===0,'old server without contract never receives replay');
    assert(O.get().queue[0].id===originalOp.id&&O.get().queue[0].sent===false&&O.get().queue[0].waiting==='server_upgrade_required','old server retains unsent operation');
    missingStatus=true;
    assert(await O.flush(user)===false&&postCount===0,'missing status does not fall back');
    missingStatus=false;serverContract='safe-v1';failRoute=true;
    assert(await O.flush(user)===false&&postCount===1,'rollback after status handled without legacy replay');
    assert(O.get().queue[0].id===originalOp.id&&O.get().queue[0].sent&&O.get().queue[0].waiting==='server_upgrade_required','ambiguous transmitted operation retained');
    failRoute=false;
    const send=O.flush(user);
    for(let i=0;i<100&&!resolveSend;i++)await Promise.resolve();
    assert(resolveSend&&sentPayload.ops[0].id===originalOp.id&&sentPayload.ops[0].grant===originalOp.grant,'compatible retry uses original operation');
    assert(O.get().queue[0].sent===true,'sent flag');
    assert(Object.keys(sentPayload.ops[0]).sort().join()==='grant,id','only signed grant transmitted');
    await rejects(()=>O.confirmReady(event,event.readiness[0]),'inflight immutable');
    resolveSend([{id:sentPayload.ops[0].id,status:'applied'}]);await send;
    const states=O.get().window.events[0].readiness;
    assert(O.get().queue.length===0&&states[0].ready&&states[0].grant===null&&!states[1].ready,'independent readiness receipt');
    const task=O.get().window.tasks.find(x=>x.id===17);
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
    const reopened=O.get().window.tasks.find(x=>x.id===17);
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
    const custody=O.get().window.tasks.find(x=>x.id===20),goal=O.get().window.rewards[0];
    assert(O.rewardProgress(O.get(),goal,today)===1,'accepted personal counts and undo subtracts');
    await rejects(()=>O.requestReward(goal),'unachieved reward refused');
    // Partial checklist and previous-day baseline calculations are pure
    // projections; keep the persistent fixture unchanged.
    const hypothetical=env.structuredClone(O.get());
    hypothetical.queue=[{id:'partial-checklist',occurrence:20,steps:[true,false],finish:false}];
    assert(!O.project(hypothetical,tomorrow).covered.has(21)&&O.rewardProgress(hypothetical,goal,today)===1,'partial checklist is not completion');
    hypothetical.queue=[{id:'past-personal',personal:{title:'Yesterday'},finish:true,day:env.dayPlus(today,-1)}];
    assert(O.rewardProgress(hypothetical,goal,today)===1,'expired personal completion does not count');
    hypothetical.window.reward_projection=0;
    assert(O.rewardProgress(hypothetical,goal,today)===goal.progress,'old snapshot uses server progress');
    await O.complete(custody,true);
    assert(O.project(O.get(),tomorrow).covered.has(21)&&!O.project(O.get(),tomorrow).covered.has(22),'only continuous period suppressed');
    assert(O.rewardProgress(O.get(),goal,today)===2,'pending custody counts once');
    await O.requestReward(goal);
    const requestedId=O.get().queue.find(x=>x.reward_id===goal.id).id;
    await O.requestReward(goal,null);
    assert(O.get().queue.find(x=>x.reward_id===goal.id)?.id===requestedId,'duplicate reward preserves immutable ID');
    await O.complete(custody,false);
    assert(!O.project(O.get(),tomorrow).covered.has(21)&&O.rewardProgress(O.get(),goal,today)===1,'cancel restores later task and progress');
    await O.requestReward(goal);
    assert(O.get().queue.length===0,'cancel reward even below target');
    await O.requestReward(goal,requestedId);
    assert(O.get().queue.length===0,'duplicate reward cancellation leaves the queue empty');
    await O.complete(custody,true);
    await O.requestReward(goal);
    await O.complete(custody,false);
    await O.complete(custody,true); // reward is now earlier in queue
    resolveSend=null;
    const projectedSend=O.flush(user);
    for(let i=0;i<100&&!resolveSend;i++)await Promise.resolve();
    assert(resolveSend&&sentPayload.ops.length===1&&sentPayload.ops[0].grant==='custody-a','prerequisite before reward');
    const pendingReply=resolveSend;resolveSend=null;
    pendingReply([{id:sentPayload.ops[0].id,status:'not_due'}]);
    await projectedSend;
    assert(O.get().queue.length===2&&O.get().queue.find(x=>x.reward_id===40).sent===false,'reward not sent with unresolved prerequisite');
    resolveSend=null;
    const projectedRetry=O.flush(user);
    for(let i=0;i<100&&!resolveSend;i++)await Promise.resolve();
    assert(resolveSend&&sentPayload.ops[0].grant==='custody-a','retry prerequisite first');
    const retryReply=resolveSend;resolveSend=null;
    retryReply([{id:sentPayload.ops[0].id,status:'applied'}]);
    for(let i=0;i<100&&!resolveSend;i++)await Promise.resolve();
    assert(resolveSend&&sentPayload.ops.length===1&&sentPayload.ops[0].grant==='reward-grant','reward follows task receipt');
    resolveSend([{id:sentPayload.ops[0].id,status:'applied'}]);await projectedRetry;
    assert(O.project(O.get(),tomorrow).covered.has(21)&&O.get().window.rewards[0].requested,'projection retained after receipts');
    const rejectedRoutine=O.get().window.personal_routines[0];
    const staleTask=O.get().window.tasks.find(x=>x.id===23);
    await O.complete(staleTask,true);
    await O.addPersonal(rejectedRoutine,{title:'Rejected A',day:today,due_time:null});
    await O.addPersonal(rejectedRoutine,{title:'Rejected B',day:today,due_time:null});
    resolveSend=null;
    const rejectedSend=O.flush(user);
    for(let i=0;i<100&&!resolveSend;i++)await Promise.resolve();
    assert(resolveSend&&sentPayload.ops.length===3,'task and two drafts transmitted');
    resolveSend(sentPayload.ops.map(x=>({id:x.id,status:'conflict'})));await rejectedSend;
    const rejected=O.get().conflicts;
    assert(rejected.length===3&&O.get().queue.length===0,'all rejections retained');
    assert(!O.get().window.tasks.find(x=>x.id===23).grant,'rejected task grant quarantined');
    await O.resolveConflict('missing');
    assert(O.get().conflicts.length===3,'unknown conflict id harmless');
    await O.resolveConflict(rejected[0].id);
    assert(O.get().conflicts.length===2&&O.get().conflicts[0].id===rejected[1].id,'only selected conflict removed');
    await rejects(()=>O.complete(staleTask,true),'dismissal cannot reactivate rejected task grant');
    await O.resolveConflict(rejected[1].id);
    assert(O.get().window.personal_routines[0].personal_grant==='personal-create','shared routine capability retained');
    await O.load();
    assert(O.get().conflicts.length===1,'unreviewed conflict survives restart');
    await O.resolveConflict(rejected[2].id);
    assert(O.get().conflicts.length===0&&O.get().needsRefresh,'review does not replay');
    assert(O.packingConflict({checked:false,event_id:3,day:today,item:'Pencil',grant:'old'}, {id:3,day:today},{name:'Pencil',grant:'new'}),'packing conflict survives token renewal');
    assert(!O.packingConflict({checked:false,event_id:3,day:today,item:'Pencil'}, {id:3,day:tomorrow},{name:'Pencil',grant:'new'}),'packing conflict does not block another date');
    assert(O.readinessConflict({event_id:3,event_day:tomorrow,ready_anchor:'departure',grant:'old'},event,{anchor:'departure',grant:'new'}),'readiness conflict survives token renewal');
    assert(!O.readinessConflict({event_id:3,event_day:tomorrow,ready_anchor:'departure'},event,{anchor:'preparation',grant:'new'}),'different readiness anchor remains available');
    await O.rememberWeather(user,today,{temperature:6,icon:'rain',fetched:Date.now()/1000,stale:false,lat:50,lon:4,label:'private'});
    assert(O.get().weather.temperature===6&&!Object.hasOwn(O.get().weather,'lat')&&!Object.hasOwn(O.get().weather,'label'),'minimized weather');
    await O.rememberWeather(user,today,null);assert(O.get().weather===null,'weather cleared');
    const before=O.get().window;
    const stale=O.refresh(user,true);
    for(let i=0;i<100&&!resolveWindow;i++)await Promise.resolve();
    assert(resolveWindow,'snapshot fetch started');
    const progressBefore=O.rewardProgress(O.get(),O.get().window.rewards[0],today);
    await O.addPersonal(routine,{title:'Concurrent',day:today,due_time:null});
    await O.completePersonal(O.get().queue[0].id,true);
    resolveSend=null;
    const concurrent=O.flush(user);
    for(let i=0;i<100&&!resolveSend;i++)await Promise.resolve();
    assert(resolveSend&&sentPayload.ops[0].personal.title==='Concurrent','concurrent replay starts during snapshot fetch');
    resolveSend([{id:sentPayload.ops[0].id,status:'applied'}]);await concurrent;
    assert(O.get().queue.length===0&&O.rewardProgress(O.get(),O.get().window.rewards[0],today)===progressBefore+1,'concurrent queue drained with accepted receipt');
    resolveWindow({...before,role:'child',replay_contract:'safe-v1',delivery_nonce:'stale-delivery'});
    assert(await stale===false&&O.get().window.delivery_nonce!=='stale-delivery'&&ackCount===0
        &&O.rewardProgress(O.get(),O.get().window.rewards[0],today)===progressBefore+1,'stale snapshot cannot erase receipt or acknowledge');
    resolveWindow=null;
    serverContract=undefined;
    assert(await O.refresh(user,true)===false&&!resolveWindow,'old server snapshot request avoided');
    serverContract='safe-v1';
    const obsolete=O.refresh(user,true);
    for(let i=0;i<100&&!resolveWindow;i++)await Promise.resolve();
    resolveWindow({...before,role:'child',replay_contract:undefined,delivery_nonce:'obsolete'});
    assert(await obsolete===false&&ackCount===0,'incompatible snapshot not installed');
    resolveWindow=null;
    const good=O.refresh(user,true);
    for(let i=0;i<100&&!resolveWindow;i++)await Promise.resolve();
    resolveWindow({...O.get().window,role:'child',replay_contract:'safe-v1',delivery_nonce:'new-delivery'});
    assert(await good===true&&O.get().window.delivery_nonce==='new-delivery'&&ackCount===1,'fresh compatible snapshot accepted and acknowledged');
    assert(O.localPresentation(O.get()).focus&&O.localPresentation(O.get()).appearance.palette==='ocean','focus and cached account appearance survive refresh');
    resolveWindow=null;
    const duringPack=O.refresh(user,true);
    for(let i=0;i<100&&!resolveWindow;i++)await Promise.resolve();
    assert(resolveWindow,'pre-edit snapshot fetch started');
    O.refreshAfterEdit(user);
    O.refreshAfterEdit(user);
    scheduled();
    const deliver=resolveWindow;
    resolveWindow=null;
    deliver({...O.get().window,delivery_nonce:'before-pack'});
    await duringPack;
    for(let i=0;i<100&&!resolveWindow;i++)await Promise.resolve();
    assert(resolveWindow,'packing refresh deferred until the previous snapshot finished');
    resolveWindow({...O.get().window,delivery_nonce:'after-pack'});
    for(let i=0;i<100&&ackCount<3;i++)await Promise.resolve();
    assert(O.get().window.delivery_nonce==='after-pack'&&ackCount===3,'post-edit snapshot installed and acknowledged');
}
// Exact refresh and edit implementations, with deterministic clock and IDB
// doubles. A slightly slow clock must wait for issuance, not bypass freshness.
async function admissionClock(){
    const source=src('offline-window.js');
    const code=source.slice(0,source.indexOf('\n})();')+5);
    const base=Date.parse('2026-12-06T17:14:41.800Z');
    for(const mode of ['normal','slow','parent-slow','limit','far-future','invalid-issue','wrong-day','expired',
        'wrong-account','wrong-contract','clock-back','expiry-during-wait','account-switch','unpaired',
        'generation-switch','revoked','queue-race','commit-failure','weather-race','weather-changed','weather-rejected','weather-ack-race','weather-noop','weather-revoked','weather-account-switch']){
        const user={id:1,role:mode==='parent-slow'?'parent':'child'};
        let now=base,waits=[],ack=0,writes=0;
        let data=null;
        const values=new Map([['kot-offline-generation','gen']]);
        const clone=v=>v==null?v:JSON.parse(JSON.stringify(v));
        const old={generation:'gen',local_revision:1,user,paired:true,queue:[],conflicts:[],
            window:{protocol:1,user_id:1,role:user.role,issued_at:new Date(base-10000).toISOString(),
                expires_at:new Date(base+86400000).toISOString(),first:'2026-12-06',last:'2027-01-04',timezone:'Europe/Brussels',tasks:[],events:[]}};
        if(mode==='queue-race'||mode==='commit-failure'||mode.startsWith('weather-'))data={...clone(old),weather:null,weatherDay:old.window.first};
        if(mode==='weather-noop')data.weather={temperature:6,icon:'rain',fetched:base/1000};
        const before=clone(data);
        const offset=mode==='normal'||mode==='expired'?-1000:mode==='limit'?5000:mode==='far-future'?5001:1624;
        const delivery={...old.window,user_id:['wrong-account','weather-rejected'].includes(mode)?2:1,
            replay_contract:mode==='wrong-contract'?'obsolete':'safe-v1',delivery_nonce:'delivery',request_id:'request',
            issued_at:mode==='invalid-issue'?'invalid':mode==='slow'?'2026-12-06T17:14:43.424123+00:00':new Date(base+offset).toISOString(),
            expires_at:new Date(mode==='expired'?base:mode==='expiry-during-wait'?base+offset+1:base+30*86400000).toISOString(),
            first:mode==='wrong-day'?'2026-12-07':old.window.first};
        class Clock extends Date{constructor(...args){super(...(args.length?args:[now]));}static now(){return now;}}
        const db={transaction(_,modeName){
            let next=clone(data),changed=false,aborted=false;
            const tx={};
            const store={get(){const req={};queueMicrotask(()=>{
                if(aborted)return;req.result=data===null?undefined:clone(data);req.onsuccess?.();
                queueMicrotask(()=>{if(aborted)return;
                    if(mode==='commit-failure'&&modeName==='readwrite'){tx.error=Error('write failure');tx.onabort?.();return;}
                    if(changed){data=next;writes++;}tx.oncomplete?.();});
            });return req;},put(value){next=clone(value);changed=true;},delete(){next=null;changed=true;}};
            tx.objectStore=()=>store;tx.abort=()=>{aborted=true;queueMicrotask(()=>tx.onabort?.());};return tx;
        }};
        const env={Date:Clock,window:{indexedDB:true,addEventListener(){}},
            indexedDB:{open(){const req={result:db};queueMicrotask(()=>req.onsuccess?.());return req;}},
            localStorage:{getItem:k=>values.get(k)??null,setItem:(k,v)=>values.set(k,v)},
            crypto:{randomUUID:()=> 'synthetic-id'},
            me:user,paired:true,offlineMode:false,
            api:async(p,m,body)=>{
                if(p==='/offline/v1/status')return {replay_contract:'safe-v1'};
                if(p===(user.role==='parent'?'/offline/v1/parent-window':'/offline/v1/window')){
                    if(mode==='weather-race')await O.rememberWeather(user,old.window.first,null);
                    if(['weather-changed','weather-rejected','weather-revoked','weather-account-switch'].includes(mode))await O.rememberWeather(user,old.window.first,{temperature:6,icon:'rain',fetched:base/1000});
                    return clone(delivery);
                }
                assert(p==='/offline/v1/ack'&&body.delivery_nonce==='delivery','exact acknowledgement');
                if(mode==='weather-ack-race')await O.rememberWeather(user,old.window.first,{temperature:7,icon:'cloud',fetched:base/1000});
                ack++;return {};
            },retireLegacy(){},
            setTimeout(fn,delay){
                waits.push(delay);
                if(mode==='clock-back')now-=1000;
                else now+=delay+(mode==='expiry-during-wait'?1:0);
                if(mode==='account-switch'||mode==='weather-account-switch')env.switchAccount();
                if(mode==='unpaired')env.unpair();
                if(mode==='generation-switch')values.set('kot-offline-generation','next');
                if(mode==='revoked'||mode==='weather-revoked')values.set('kot-offline-generation','revoked:next:gen');
                if(mode==='queue-race')data={...clone(old),local_revision:2,queue:[{id:'pending'}]};
                queueMicrotask(fn);
            }};
        const factory=new Function('env',`const {Date,window,indexedDB,localStorage,crypto,offlineMode,api,retireLegacy,setTimeout}=env;
            let {me,paired}=env;env.switchAccount=()=>{me={id:2,role:'child'}};env.unpair=()=>{paired=false};
            ${code}
            return OfflineWindow;`);
        const O=factory(env);await O.load();
        if(mode==='weather-noop'){
            await O.rememberWeather(user,old.window.first,{...before.weather,lat:50,label:'private'});
            assert(writes===0&&JSON.stringify(data)===JSON.stringify(before),'identical forecast is not a storage revision');
        }
        if(offset>0)assert(!O.fresh(delivery),'future window stays inadmissible before wait: '+mode);
        const accepted=await O.refresh(user,true);
        const ok=['normal','slow','parent-slow','limit','weather-race','weather-changed','weather-ack-race','weather-noop'].includes(mode);
        // Drain the deferred optional write after the authoritative refresh settles.
        for(let i=0;i<30;i++)await Promise.resolve();
        assert(accepted===ok,'clock admission '+mode);
        assert(ack===Number(ok)&&writes===Number(ok)+Number(['weather-rejected','weather-ack-race'].includes(mode)),'commit and ack '+mode);
        if(ok){assert(data.window.issued_at===delivery.issued_at&&data.window.expires_at===delivery.expires_at&&O.fresh(data.window),'unchanged valid lifetime '+mode);}
        else if(mode==='queue-race')assert(data.queue[0].id==='pending','concurrent queue retained');
        else if(mode==='weather-rejected')assert(data.window.issued_at===before.window.issued_at&&data.weather.temperature===6,'rejected delivery preserves prior window and deferred forecast');
        else assert(JSON.stringify(data)===JSON.stringify(before),'rejection preserves disk '+mode);
        if(mode==='weather-changed'||mode==='weather-ack-race')assert(data.weather.temperature===(mode==='weather-changed'?6:7),'latest forecast retained '+mode);
        const waitsExpected=['slow','parent-slow','limit','clock-back','expiry-during-wait','account-switch','unpaired','generation-switch','revoked','queue-race','commit-failure','weather-race','weather-changed','weather-ack-race','weather-noop','weather-revoked','weather-account-switch'].includes(mode);
        assert(waits.length===Number(waitsExpected)&&(!waits.length||waits[0]===offset),'one bounded wait '+mode);
    }
}
// The essential offline window must be requested after authentication even if
// the optional dashboard/agenda or preferences cannot be loaded.
async function initialWindow(){
    const source=src('extended.js');
    const fragment=source.slice(source.indexOf('async function loadOptions(){'),source.indexOf('function soundDone('));
    const child={id:1,role:'child'},other={id:2,role:'child'};
    for(const mode of ['normal','options-error','legacy-error','account-switch','offline','unpaired','parent']){
        let me=mode==='parent'?{id:3,role:'parent'}:child,paired=mode!=='unpaired',offlineMode=false;
        const calls=[];
        const run=new Function('env',`let {me,paired,offlineMode}=env;const {fam,applyOptions,OfflineWindow,syncOffline,snapshot,offlineView}=env;
            const switchAccount=()=>{me=env.other};const enterOffline=()=>{offlineMode=true};
            ${fragment} return {loadOptions,switchAccount,enterOffline};`);
        let session;
        const env={me,paired,offlineMode,other,
            fam:async()=>{
                calls.push('options');
                if(mode==='options-error')throw Error('preferences unavailable');
                if(mode==='offline')throw Object.assign(Error('offline'),{network:true});
                if(mode==='account-switch')session.switchAccount();
                return {};
            },applyOptions(){},syncOffline:async()=>{calls.push('legacy');if(mode==='legacy-error')throw Error('legacy unavailable')},
            OfflineWindow:{get:()=>mode==='offline'?{}:null,flush:async()=>calls.push('flush'),refresh:async user=>{assert(user===child,'refresh bound to the authenticated child');calls.push('refresh')}},
            snapshot:()=>null,offlineView:()=>session.enterOffline()};
        session=run(env);await session.loadOptions();
        const expected=['normal','options-error','legacy-error'].includes(mode);
        assert(calls.includes('refresh')===expected,'initial offline refresh: '+mode);
        if(mode==='normal')assert(calls.join(',')==='options,legacy,flush,refresh','replay before refresh');
        if(mode==='account-switch')assert(calls.join(',')==='options','no stale account bootstrap');
    }
}
async function reviewMarkup(){
    const source=src('offline-window.js');
    const fragment=source.slice(source.indexOf('const OFFLINE_WINDOW_NOTICE='),source.indexOf('function bindConflictReview('));
    const escape=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
    const helpers=new Function('esc','fmt',fragment+'\nreturn {conflictMarkup,conflictIntent,OFFLINE_WINDOW_NOTICE}')(escape,String);
    const label=helpers.OFFLINE_WINDOW_NOTICE.en;
    const rejected=[{id:'one',title:'<img onerror=alert(1)>',day:'2026-12-02',grant:'secret-capability',undo:true},
        {id:'two',title:'Bag',day:'2026-12-02',checked:false},
        {id:'three',title:'Steps',day:'2026-12-02',steps:[true,false],finish:false}];
    // Recovery of a revoked legacy queue retains both occurrence and completed.
    const legacy={id:'legacy',occurrence:9,title:'Bag',day:'2026-12-02',completed:false};
    const legacyReview=helpers.conflictMarkup([legacy],label,true,true);
    assert(legacyReview.includes(label.undo)&&!legacyReview.includes(label.finish),'legacy undo after revocation');
    assert(helpers.conflictIntent({...legacy,completed:true},label)===label.finish,'legacy completion');
    const visible=helpers.conflictMarkup(rejected,label);
    assert(visible.includes('&lt;img')&&!visible.includes('<img')&&!visible.includes('secret-capability'),'review escapes titles and omits grants');
    assert(visible.includes('data-sync-conflict="one"')&&visible.includes('data-sync-conflict="two"'),'one control per conflict');
    assert(visible.includes(label.undo)&&visible.includes(label.packOff)&&visible.includes('1/2'),'intent shown');
    const hidden=helpers.conflictMarkup(rejected,label,false);
    assert(!hidden.includes('Bag')&&!hidden.includes('data-sync-conflict')&&hidden.includes('3'),'expired review counts only');
    for(const lang of ['en','fr','nl','de'])assert(helpers.OFFLINE_WINDOW_NOTICE[lang].confirmDiscard,'primary confirmation translation');
    assert(visible.includes('aria-label="'+label.discard+' · Bag · 2026-12-02 · '+label.packOff+'"'),'named removal button');
    const clearCode=source.slice(source.indexOf('function confirmLocalClear('),source.indexOf('function syncNotice('));
    const prompt=new Function('OfflineWindow','legacyRecord','language','confirmAction','F','source',fragment+clearCode+'return confirmLocalClear(source);');
    for(const language of ['en','fr','nl','de','sv']){
        const labels=helpers.OFFLINE_WINDOW_NOTICE[language]||label;
        for(const [saved,legacy,expected] of [
            [{queue:[],conflicts:[]},null,labels.clearSaved],
            [{queue:[{}],conflicts:[]},null,labels.clearPending],
            [{queue:[],conflicts:[{}]},null,labels.clearPending],
            [null,{value:{queue:[],legacy_conflicts:[{}]}},labels.clearPending]
        ]){
            let seen;
            const button={};
            const answer=await prompt({get:()=>saved},()=>legacy,language,async(source,message,action,danger)=>{
                assert(source===button&&action==='clear_local'&&danger);
                seen=message;return false;
            },key=>key,button);
            assert(!answer&&seen&&seen===expected,'cancel local clear with the correct warning '+language);
        }
    }
}
async function run(){await legacy();await readiness();await admissionClock();await initialWindow();await reviewMarkup();console.log('Offline legacy queue, readiness, undo, personal completion, custody/reward projection, individual conflict review, rollback/revision protection, local presentation, native expiry, 25 clock and weather concurrency admission scenarios, initial window and weather contracts: PASS')}
run().catch(error=>{console.error(error);process.exitCode=1});
