'use strict';
// A single origin/account cache. No tokens other than device-bound grants are stored here.
// Writes are serialized by IndexedDB transactions; a generation marker invalidates stale
// asynchronous writes after logout or account switching, including in another browser tab.
const OfflineWindow=(()=>{
    const DB='kot-offline-window-v1', GEN='kot-offline-generation', CHANGE='kot-offline-change';
    const REPLAY_CONTRACT='safe-v1';
    let opening=null, state=null, generation=null, refreshing=false, flushing=false, syncing=false, weatherCandidate=null, blocked=false;
    // Custom-scheme WebKit documents may not expose randomUUID, although
    // getRandomValues is available. Preserve UUIDv4 format and entropy.
    function randomOperationId(){
        if(typeof crypto.randomUUID==='function')return crypto.randomUUID();
        const b=crypto.getRandomValues(new Uint8Array(16));b[6]=(b[6]&15)|64;b[8]=(b[8]&63)|128;
        const h=Array.from(b,v=>v.toString(16).padStart(2,'0')).join('');
        return h.slice(0,8)+'-'+h.slice(8,12)+'-'+h.slice(12,16)+'-'+h.slice(16,20)+'-'+h.slice(20);
    }
    const revision=s=>Number.isSafeInteger(s?.local_revision)?s.local_revision:0;
    const valid=s=>s?.window?.protocol===1 && s.generation===generation;
    function marker(){
        try{
            let value=localStorage.getItem(GEN);
            if(!value){value=randomOperationId();localStorage.setItem(GEN,value);}
            return value;
        }catch{return null;}
    }
    // A confirmed 401 is not a network outage or an explicit local erase.
    // The generation barrier is synchronous and durable across a restart;
    // both previous and proposed generations remain inaccessible until the
    // same authorized account completes the recovery transaction.
    function recoveryInfo(raw){
        const match=typeof raw==='string'&&/^revoked:([a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}):([A-Za-z0-9_-]{1,128})$/.exec(raw);
        return match&&match[1]!==match[2]?{raw,next:match[1],previous:match[2]}:null;
    }
    function isLocked(){return blocked||marker()?.startsWith('revoked:')===true;}
    function recoveryFailure(){return Error(typeof F==='function'?F('offline_storage_error'):'Local storage unavailable');}
    function ownerOf(user){
        if(!user||!Number.isSafeInteger(user.id)||user.id<1||!['child','parent'].includes(user.role)||user.scoped)throw recoveryFailure();
        return {id:user.id,role:user.role};
    }
    function combineOwners(a,b){
        if(a&&b&&(a.id!==b.id||a.role!==b.role))throw recoveryFailure();
        return a||b;
    }
    function reviewIntents(queue,conflicts){
        if(!Array.isArray(queue)||!Array.isArray(conflicts)||queue.length+conflicts.length>40000)throw recoveryFailure();
        const ids=new Set();
        return [...conflicts,...queue].map(op=>{
            if(!op||typeof op.id!=='string'||!op.id||op.id.length>128||ids.has(op.id))throw recoveryFailure();
            ids.add(op.id);
            // Preserve the intention and its immutable ID, not replay rights.
            const {grant,...review}=op;
            return review;
        });
    }
    function projectRevoked(raw,info){
        if(raw===null||raw===undefined)return {owner:null,next:null};
        if(!raw||![info.previous,info.next].includes(raw.generation))throw recoveryFailure();
        // Two independent 401s may lock the same old generation with
        // different proposed UUIDs (worker and foreground). Both barriers
        // are valid only against that exact previous generation.
        const durable=raw.revocation_marker===undefined?null:recoveryInfo(raw.revocation_marker);
        if(raw.revocation_marker!==undefined&&(!durable||durable.previous!==info.previous||
            raw.generation!==info.previous))throw recoveryFailure();
        if(Object.keys(raw).sort().join(',')==='generation,revocation_marker'&&durable)
            return {owner:null,next:null};
        const owner=ownerOf(raw.user),w=raw.window;
        if(!w||w.protocol!==1||w.user_id!==owner.id||(w.role!==undefined&&w.role!==owner.role)||
            !Number.isSafeInteger(raw.local_revision)||raw.local_revision<0||
            !Array.isArray(raw.queue)||!Array.isArray(raw.conflicts)||
            (owner.role==='child'&&raw.paired!==true)||(owner.role==='parent'&&raw.queue.length))throw recoveryFailure();
        // On retry the proposed generation may already be committed. Only
        // the expired projection is valid under that not-yet-published ID.
        if(raw.generation===info.next&&(raw.queue.length||w.expires_at!=='1970-01-01T00:00:00Z'||
            !Array.isArray(w.tasks)||w.tasks.length||!Array.isArray(w.events)||w.events.length))throw recoveryFailure();
        return {owner,next:{generation:info.next,local_revision:raw.local_revision,user:owner,paired:raw.paired===true,
            needsRefresh:true,queue:[],conflicts:reviewIntents(raw.queue,raw.conflicts),
            window:{protocol:1,user_id:owner.id,role:owner.role,timezone:'UTC',
                first:'1970-01-01',last:'1970-01-01',issued_at:'1970-01-01T00:00:00Z',
                expires_at:'1970-01-01T00:00:00Z',tasks:[],events:[]}}};
    }
    function projectLegacy(record){
        if(!record)return {owner:null,next:null};
        const raw=record.value,owner=ownerOf(raw.user);
        if(owner.role!=='child')throw recoveryFailure();
        const conflicts=reviewIntents(raw.queue,raw.legacy_conflicts??[]);
        const items=new Map(raw.items.map(item=>[item.id,item.title]));
        return {owner,next:{user:owner,saved:0,items:[],agenda:[],material:[],queue:[],
            legacy_conflicts:conflicts.map(op=>({...op,day:op.day??raw.day,title:op.title??items.get(op.occurrence)??String(op.occurrence??'')}))}};
    }
    function authorizeRecovery(owner,user,isPaired){
        if(owner&&(!user||owner.id!==user.id||owner.role!==user.role||user.scoped||
            (owner.role==='child'&&isPaired!==true)))throw Error((OFFLINE_WINDOW_NOTICE[language]||OFFLINE_WINDOW_NOTICE.en).recoveryRequired);
    }
    async function rewriteStored(markerExpected,transform){
        const db=await open();
        return new Promise((resolve,reject)=>{
            const tx=db.transaction('state','readwrite'),store=tx.objectStore('state');
            const req=store.get('current');let next=null;
            req.onsuccess=()=>{
                try{
                    if(marker()!==markerExpected)throw recoveryFailure();
                    next=transform(req.result??null);
                    if(next===(req.result??null))return;
                    if(next===null)store.delete('current');else store.put(next,'current');
                }catch{tx.abort();}
            };
            tx.oncomplete=()=>resolve(next);
            tx.onerror=()=>reject(tx.error||recoveryFailure());
            tx.onabort=()=>reject(tx.error||recoveryFailure());
        });
    }
    async function lockSession(expected=undefined){
        const previous=marker();
        if(expected!==undefined&&previous!==expected)return false;
        blocked=true;state=null;weatherCandidate=null;
        if(previous?.startsWith('revoked:')){generation=previous;blocked=false;return true;}
        const next=randomOperationId(),info=recoveryInfo('revoked:'+next+':'+previous);
        if(!info||!previous)throw recoveryFailure();
        try{localStorage.setItem(GEN,info.raw);generation=info.raw;blocked=false;return true;}
        catch{
            // Quota/disabled localStorage: preserve the entire source with an
            // IndexedDB recovery marker. Reload will reinstate the barrier
            // before reading any cache. No best-effort erasure of intentions.
            await rewriteStored(info.previous,prior=>{
                if(prior&&prior.generation!==info.previous)throw recoveryFailure();
                return {...(prior||{generation:info.previous}),revocation_marker:info.raw};
            });
            throw recoveryFailure();
        }
    }
    async function recoveryOwner(){
        const info=recoveryInfo(marker());
        if(!info)throw recoveryFailure();
        const legacy=projectLegacy(readLegacyRecovery()),raw=await read();
        if(marker()!==info.raw)throw recoveryFailure();
        return combineOwners(projectRevoked(raw,info).owner,legacy.owner);
    }
    async function recover(user,isPaired,current){
        const info=recoveryInfo(marker());
        if(!info)throw recoveryFailure();
        const legacy=readLegacyRecovery(),oldLegacy=projectLegacy(legacy);
        current();
        const next=await rewriteStored(info.raw,raw=>{
            current();
            const projection=projectRevoked(raw,info);
            authorizeRecovery(combineOwners(projection.owner,oldLegacy.owner),user,isPaired);
            return projection.next;
        });
        current();
        // The marker is published last, after both stores are projected.
        // On failure or process termination the same proposed ID can resume.
        if(marker()!==info.raw||localStorage.getItem('kot-offline-v2')!==(legacy?.raw??null))throw recoveryFailure();
        if(legacy)localStorage.setItem('kot-offline-v2',JSON.stringify(oldLegacy.next));
        current();
        if(marker()!==info.raw)throw recoveryFailure();
        localStorage.setItem(GEN,info.next);
        generation=info.next;state=next;blocked=false;weatherCandidate=null;
    }
    function open(){
        if(!opening)opening=new Promise((resolve,reject)=>{
            if(!window.indexedDB){reject(Error('IndexedDB unavailable'));return;}
            const request=indexedDB.open(DB,1);
            request.onupgradeneeded=()=>request.result.createObjectStore('state');
            let abandoned=false;
            request.onsuccess=()=>{
                const db=request.result;
                if(abandoned){db.close();return;}
                // Do not pin a dead connection, or block an explicit browser
                // storage cleanup or database upgrade in a second window.
                db.onclose=()=>{opening=null;};
                db.onversionchange=event=>{
                    db.close();opening=null;
                    if(event.newVersion===null){
                        state=null;weatherCandidate=null;
                        if(typeof offlineMode!=='undefined'&&offlineMode){resetSession(true);loginView();}
                    }
                };
                resolve(db);
            };
            request.onerror=()=>reject(request.error);
            request.onblocked=()=>{abandoned=true;reject(Error('IndexedDB blocked'));};
        }).catch(error=>{opening=null;throw error;});
        return opening;
    }
    async function read(){
        const db=await open();
        return new Promise((resolve,reject)=>{
            const tx=db.transaction('state','readonly');
            const req=tx.objectStore('state').get('current');
            tx.oncomplete=()=>resolve(req.result===undefined?null:req.result);
            tx.onabort=()=>reject(tx.error||recoveryFailure());
            req.onerror=()=>reject(req.error);
        });
    }
    async function edit(transform, expected=generation){
        if(isLocked())throw recoveryFailure();
        const db=await open();
        return new Promise((resolve,reject)=>{
            const tx=db.transaction('state','readwrite'), store=tx.objectStore('state');
            let next=null, changed=false;
            const req=store.get('current');
            req.onsuccess=()=>{
                if(!expected||marker()!==expected||isLocked()||req.result?.generation===expected&&req.result?.revocation_marker!==undefined){tx.abort();return;}
                try{
                    const prior=req.result?.generation===expected?req.result:null;
                    next=transform(prior);
                    if(next===prior)return;
                    changed=true;
                    if(next){
                        next={...next,generation:expected,local_revision:revision(prior)+1};
                        store.put(next,'current');
                    }else store.delete('current');
                }catch{tx.abort();}
            };
            tx.oncomplete=()=>{
                if(marker()===expected&&!isLocked()){
                    generation=expected;
                    if(!next||!state||revision(next)>=revision(state))state=next;
                    if(changed)try{localStorage.setItem(CHANGE,randomOperationId())}catch{}
                }
                resolve(state);
            };
            tx.onerror=()=>reject(tx.error||Error('Local storage unavailable'));
            tx.onabort=()=>reject(tx.error||Error('Account changed'));
        });
    }
    async function reloadState(){
        const expected=generation;
        if(!expected)return;
        const data=await read();
        if(marker()!==expected||generation!==expected)return;
        if(data?.generation===expected&&data.revocation_marker!==undefined){
            blocked=true;state=null;
            const info=recoveryInfo(data.revocation_marker);
            if(info?.previous===expected){
                try{localStorage.setItem(GEN,info.raw);generation=info.raw;blocked=false;}catch{}
            }
            // A worker may have persisted the lock while this renderer
            // is still displaying a private snapshot.
            if(typeof me!=='undefined'&&me&&typeof resetSession==='function'){
                resetSession(true);loginView();
            }
            return;
        }
        if(isLocked()){state=null;return;}
        if(valid(data)&&(!state||revision(data)>=revision(state)))state=data;
        else if(!data||!valid(data))state=null;
    }
    async function load(){
        generation=marker();
        state=null;
        if(!generation){blocked=true;return;}
        try{await reloadState()}catch{state=null;blocked=true;}
    }
    function ensureAccount(user,isPaired){
        const saved=get();
        if(saved&&(!user||saved.user.id!==user.id||saved.user.role!==user.role||user.scoped||user.role==='child'&&!isPaired))clear();
    }
    async function clear(){
        state=null;weatherCandidate=null;
        let expected;
        try{
            const active=localStorage.getItem(GEN);
            if(generation&&active&&active!==generation)return;
            expected=randomOperationId();
            localStorage.setItem(GEN,expected);generation=expected;blocked=false;
        }catch{
            generation=null;blocked=true;
            if(typeof toast==='function')toast(F('offline_storage_error'));
            return;
        }
        try{
            // The marker above synchronously invalidates the old account.
            // Ordinary edits cannot see that record anymore. Delete it in
            // the same transaction as the generation check. Keep any new
            // profile already written after the barrier.
            await rewriteStored(expected,raw=>raw?.generation===expected?raw:null);
        }catch{
            if(marker()===expected&&typeof toast==='function')toast(F('offline_storage_error'));
        }
    }
    function get(){
        return !isLocked()&&valid(state)&&marker()===generation?state:null;
    }
    function civilDay(zone,now=new Date()){
        const parts=Object.fromEntries(new Intl.DateTimeFormat('en-CA',{
            timeZone:zone,year:'numeric',month:'2-digit',day:'2-digit'
        }).formatToParts(now).map(x=>[x.type,x.value]));
        return parts.year+'-'+parts.month+'-'+parts.day;
    }
    function nativeExpiry(zone,day,limit=Infinity,now=Date.now()){
        try{
            if(typeof zone!=='string'||!zone||typeof day!=='string'||!Number.isFinite(now)||typeof limit!=='number'||Number.isNaN(limit))return 0;
            const fmt=new Intl.DateTimeFormat('en-CA',{timeZone:zone,year:'numeric',month:'2-digit',day:'2-digit'});
            const civil=t=>{
                const parts=Object.fromEntries(fmt.formatToParts(new Date(t)).map(x=>[x.type,x.value]));
                return parts.year+'-'+parts.month+'-'+parts.day;
            };
            if(civil(now)!==day)return 0;
            // Find the first millisecond outside this civil day, including DST.
            let lo=Math.floor(now),hi=lo+36*3600000;
            if(civil(hi)===day)return 0;
            while(hi-lo>1){
                const mid=Math.floor((lo+hi)/2);
                if(civil(mid)===day)lo=mid;else hi=mid;
            }
            const until=Math.floor(Math.min(hi,limit,now+86400000));
            return until>now?until:0;
        }catch{return 0;}
    }
    function nativePayload(done,total,next,language,zone,day,limit=Infinity,now=Date.now()){
        const valid_until=nativeExpiry(zone,day,limit,now);
        if(!valid_until)return {type:'clear'};
        return {type:'snapshot',done,total,next:Number.isFinite(next)&&next>now&&next<=now+2*86400000?Math.floor(next):0,
            valid_until,language};
    }
    function fresh(w,now=Date.now()){
        try{
            if(!Number.isFinite(Date.parse(w?.issued_at))||!Number.isFinite(Date.parse(w?.expires_at))||Date.parse(w.issued_at)>now||now>=Date.parse(w.expires_at))return false;
            const day=civilDay(w.timezone,new Date(now));
            return day>=w.first&&day<=w.last;
        }catch{return false;}
    }
    function project(saved,live){
        const queue=new Map(saved.queue.filter(x=>x.occurrence!==undefined).map(x=>[x.occurrence,x]));
        const covered=new Set(),done=new Set(),groups=new Set(),deltas=[];
        // A pending or accepted completion suppresses only later occurrences
        // in the exact server-described group. A partial checklist never does.
        const tasks=[...saved.window.tasks].sort((a,b)=>a.day.localeCompare(b.day)||a.id-b.id);
        for(const row of tasks){
            if(row.day>live)break;
            const op=queue.get(row.id);
            const completed=!op?.undo&&(!!row.completed_at||!!(op&&(op.steps===undefined||op.finish===true)));
            const group=row.custody_group;
            const duplicate=group!==undefined&&groups.has(group)&&!row.completed_at;
            if(duplicate)covered.add(row.id);
            if(completed&&!duplicate){
                done.add(row.id);
                if(group!==undefined)groups.add(group);
            }
            if(saved.window.reward_projection===1){
                const own=completed&&!duplicate&&(op&&!op.undo&&(!row.completed_at||row.completed_by===saved.user.id)
                    ||row.completed_by===saved.user.id);
                const delta=Number(!!own)-Number(row.reward_counted===true);
                if(delta)deltas.push({day:row.day,delta});
            }
        }
        // Include pending personal completions only while the current-day
        // server rule could still accept them. Receipts are tracked separately.
        for(const op of saved.queue){
            if(op.personal&&op.finish===true&&op.day===live)deltas.push({day:op.day,delta:1});
        }
        return {covered,done,deltas};
    }
    function rewardProgress(saved,goal,live,view=project(saved,live)){
        if(goal.granted)return goal.target;
        if(saved.window.reward_projection!==1)return goal.progress;
        return Math.max(0,goal.progress+(goal.local_personal_progress||0)+
            view.deltas.reduce((n,x)=>n+(x.day>=goal.start_day?x.delta:0),0));
    }
    const palettes=['mint','ocean','sunset','lavender','berry','forest'];
    function appearance(value={}){
        return {palette:palettes.includes(value?.palette)?value.palette:'mint',
            sound:value?.sound===true,animations:value?.animations!==false,
            large_text:value?.large_text===true,encouragements:value?.encouragements!==false};
    }
    function localPresentation(saved){
        const local=saved?.presentation||{};
        return {appearance:appearance(local.appearance||saved?.window?.appearance),
            focus:local.focus===true,timer:timerTarget(local.timer)};
    }
    function timerTarget(value,now=Date.now()){
        // Purely local display; this clock never authorizes server operations.
        return Number.isSafeInteger(value)&&value>0&&value<=now+120*60000?value:0;
    }
    function focusItems(items,done,enabled){
        if(!enabled)return items;
        const next=items.find(item=>!done(item));
        return next?[next]:[];
    }
    async function setPresentation(patch){
        const expected=generation;
        await edit(old=>{
            if(!old||old.user.role!=='child'||old.user.id!==me?.id||!fresh(old.window))throw Error('Unavailable');
            const next={...old.presentation};
            if(Object.hasOwn(patch,'focus')){
                if(typeof patch.focus!=='boolean')throw Error('Invalid focus');
                next.focus=patch.focus;
            }
            if(Object.hasOwn(patch,'appearance')){
                const v=patch.appearance;
                if(v===null)delete next.appearance;
                else{
                    if(!v||!palettes.includes(v.palette)||['sound','animations','large_text','encouragements'].some(k=>typeof v[k]!=='boolean'))
                        throw Error('Invalid appearance');
                    next.appearance=appearance(v);
                }
            }
            if(Object.hasOwn(patch,'timerMinutes')){
                const m=patch.timerMinutes;
                if(!Number.isInteger(m)||m<0||m>120)throw Error('Invalid timer');
                next.timer=m?Date.now()+m*60000:0;
            }
            return {...old,presentation:next};
        },expected);
    }
    async function persistWeather(candidate){
        const {user,day,weather,expected}=candidate;
        if(weatherCandidate!==candidate||me!==user||!paired||offlineMode||!expected||marker()!==expected)return;
        // Weather is optional. Do not invalidate an in-flight authoritative
        // delivery with a concurrent cosmetic revision. The delivery merges
        // the latest candidate; retry this write after the refresh settles.
        if(refreshing){candidate.deferred=true;return;}
        try{
            await edit(old=>{
                if(weatherCandidate!==candidate||me!==user||!paired||offlineMode||!old||old.user.id!==user.id||old.user.role!=='child'||!fresh(old.window)
                    ||day!==civilDay(old.window.timezone))return old;
                if(refreshing){candidate.deferred=true;return old;}
                if(old.weatherDay===day&&JSON.stringify(old.weather??null)===JSON.stringify(weather))return old;
                return {...old,weather,weatherDay:day};
            },expected);
        }catch{/* Optional forecast never affects the queue. */}
    }
    async function rememberWeather(user,day,value){
        if(!user||user!==me||user.role!=='child'||!paired||offlineMode)return;
        const weather=value&&!value.stale?Object.fromEntries(['temperature','icon','fetched','stale','min','max','advice']
            .filter(k=>Object.hasOwn(value,k)).map(k=>[k,value[k]])):null;
        const candidate={user,day,weather,expected:generation,deferred:false};
        weatherCandidate=candidate;
        await persistWeather(candidate);
    }
    // If a write finishes during a snapshot or replay, the in-flight response
    // can predate the change. Coalesce clicks and fetch once after it finishes.
    let pendingUpdate=null, updateTimer=null;
    function refreshAfterEdit(user){
        if(!paired||me!==user||offlineMode)return;
        pendingUpdate={user,expected:generation};
        clearTimeout(updateTimer);
        updateTimer=setTimeout(()=>{updateTimer=null;runPendingUpdate();},650);
    }
    function runPendingUpdate(){
        if(!pendingUpdate||updateTimer||refreshing||flushing)return;
        const {user,expected}=pendingUpdate;
        pendingUpdate=null;
        if(me===user&&paired&&!offlineMode&&expected===generation)void refresh(user,true);
    }
    async function refresh(user,force=false,status=null){
        if(!user||user.scoped||!(user.role==='parent'||user.role==='child'&&paired)||refreshing||flushing||!generation)return false;
        refreshing=true;
        const expected=generation;
        try{
            await reloadState();
            if(me!==user||marker()!==expected)return false;
            const prior=get();
            if(prior&&(prior.user.id!==user.id||prior.user.role!==user.role)){clear();return false;}
            if(prior?.queue.length)return false;
            if(!force&&!prior?.needsRefresh&&prior?.window.user_id===user.id&&fresh(prior.window)
               && (user.role!=='child'||(prior.window.display_profile??'default')===(user.display_profile??'default'))
               && Date.now()-Date.parse(prior.window.issued_at)<15*60*1000)return false;
            if(user.role==='child'){
                const support=status??await replayStatus();
                if(me!==user||marker()!==expected||support?.replay_contract!==REPLAY_CONTRACT)return false;
            }
            const w=await api(user.role==='parent'?'/offline/v1/parent-window':'/offline/v1/window','POST');
            const current=()=>me===user&&marker()===expected&&!isLocked()&&(user.role!=='child'||paired);
            if(!current()||w.protocol!==1||w.user_id!==user.id||w.role!==user.role
                ||user.role==='child'&&w.replay_contract!==REPLAY_CONTRACT)return false;
            // A just-received HTTPS delivery can be slightly ahead of the
            // local clock. Wait once, without changing its lifetime or
            // allowing future-issued windows to be used offline.
            const now=Date.now(),issued=Date.parse(w.issued_at),delay=issued-now;
            if(delay>0&&delay<=5000&&fresh(w,issued))await new Promise(resolve=>setTimeout(resolve,delay));
            if(!current()||!fresh(w))return false;
            const committed=await edit(old=>{
                if(!current()||!fresh(w)||old?.queue.length||old&&old.user.id!==user.id)return old;
                // Even if a competing tab has already drained its entire queue,
                // a snapshot fetched before that write must not erase the receipt.
                if(!!old!==!!prior||revision(old)!==revision(prior))return old;
                // A competing tab may already have stored a newer delivery.
                if(old&&Date.parse(old.window.issued_at)>Date.parse(w.issued_at))return old;
                const forecast=weatherCandidate?.user===user&&weatherCandidate.expected===expected&&weatherCandidate.day===w.first?weatherCandidate:
                    old?.user.id===user.id&&old.weatherDay===w.first?{day:old.weatherDay,weather:old.weather}:null;
                return {window:quarantine(w,old?.conflicts||[]),user:{...user},paired:!!paired,needsRefresh:false,
                    weather:forecast?.weather||null,weatherDay:forecast?.day||null,
                    presentation:old?.presentation||{},
                    queue:[],conflicts:old?.window.user_id===user.id?old.conflicts:[]};
            },expected);
            if(committed?.window.delivery_nonce!==w.delivery_nonce||!current()||!fresh(w))return false;
            await api('/offline/v1/ack','POST',{delivery_nonce:w.delivery_nonce,request_id:w.request_id});
            if(me===user&&user.role==='child')retireLegacy(user);
            return true;
        }catch{/* Existing usable cache is never replaced by a failed request. */return false;}
        finally{
            refreshing=false;
            runPendingUpdate();
            const candidate=weatherCandidate;
            if(candidate?.deferred){candidate.deferred=false;void persistWeather(candidate);}
        }
    }
    async function complete(item,checked=true){
        if(item.checklist_grant)return changeChecklist(item,null,checked);
        const expected=generation;
        await edit(old=>{
            if(!old||old.user.role!=='child'||!fresh(old.window))throw Error('Expired');
            const row=old.window.tasks.find(x=>x.id===item.id);
            if(!row||row.day!==civilDay(old.window.timezone))throw Error('Invalid task');
            const queued=old.queue.find(x=>x.occurrence===row.id);
            if(row.completed_at){
                if(!row.undo_grant||row.undo_grant!==item.undo_grant||old.conflicts.some(x=>x.occurrence===row.id))
                    throw Error('Invalid undo');
                if(queued){
                    if(!queued.undo||queued.sent!==false)throw Error('Already transmitted');
                    return checked?{...old,queue:old.queue.filter(x=>x.id!==queued.id)}:old;
                }
                if(checked)return old;
                return {...old,queue:[...old.queue,{id:randomOperationId(),grant:row.undo_grant,
                    occurrence:row.id,day:row.day,title:row.title,undo:true,sent:false}]};
            }
            if(!row.grant||row.grant!==item.grant)throw Error('Invalid task');
            if(checked&&project(old,row.day).covered.has(row.id))throw Error('Already completed in this custody period');
            if(!checked){
                if(!queued||queued.sent!==false)throw Error('Already transmitted');
                return {...old,queue:old.queue.filter(x=>x.id!==queued.id)};
            }
            if(queued||old.conflicts.some(x=>x.occurrence===row.id))return old;
            // Do not change the id or grant after transmission: ambiguous failures
            // are retried with exactly the same payload.
            return {...old,queue:[...old.queue,{id:randomOperationId(),grant:row.grant,
                occurrence:row.id,day:row.day,title:row.title,sent:false}]};
        },expected);
    }
    async function changeChecklist(item,index,checked){
        const expected=generation;
        await edit(old=>{
            if(!old||old.user.role!=='child'||!fresh(old.window))throw Error('Expired');
            const row=old.window.tasks.find(x=>x.id===item.id);
            if(!row?.checklist_grant||row.checklist_grant!==item.checklist_grant||row.completed_at
                ||row.day!==civilDay(old.window.timezone))throw Error('Invalid checklist');
            const queued=old.queue.find(x=>x.occurrence===row.id);
            if(checked&&project(old,row.day).covered.has(row.id))throw Error('Already completed in this custody period');
            if(old.conflicts.some(x=>x.occurrence===row.id)||queued&&(queued.sent!==false||!Array.isArray(queued.steps)))
                throw Error('Already transmitted or conflicting');
            const original=row.steps.map(x=>x.done),steps=queued?[...queued.steps]:[...original];
            let finish=queued?.finish||false;
            if(index===null){
                if(checked&&!steps.every(Boolean))throw Error('Incomplete checklist');
                finish=checked;
            }else{
                if(!Number.isInteger(index)||index<0||index>=steps.length)throw Error('Invalid step');
                steps[index]=checked;
                if(!checked)finish=false;
            }
            const rest=old.queue.filter(x=>x.occurrence!==row.id);
            if(!finish&&steps.every((v,i)=>v===original[i]))return {...old,queue:rest};
            return {...old,queue:[...rest,{id:queued?.id||randomOperationId(),grant:row.checklist_grant,
                occurrence:row.id,day:row.day,title:row.title,steps,finish,sent:false}]};
        },expected);
    }
    function packingConflict(op,event,item){
        return !!item.grant&&op.grant===item.grant||
            typeof op.checked==='boolean'&&op.event_id===event.id&&op.day===event.day&&op.item===item.name;
    }
    function readinessConflict(op,event,state){
        return !!state.grant&&op.grant===state.grant||
            op.event_id===event.id&&op.event_day===event.day&&op.ready_anchor===state.anchor;
    }
    async function pack(event,item,checked){
        const expected=generation;
        await edit(old=>{
            if(!old||old.user.role!=='child'||!fresh(old.window))throw Error('Expired');
            const row=old.window.events.find(x=>x.id===event.id&&x.day===event.day);
            const material=row?.material.find(x=>x.name===item.name);
            if(!material?.grant||material.grant!==item.grant||row.day>dayPlus(civilDay(old.window.timezone),1))throw Error('Invalid item');
            const queued=old.queue.find(x=>x.grant===material.grant);
            if(queued){
                if(queued.sent!==false)throw Error('Already transmitted');
                if(checked===material.checked)return {...old,queue:old.queue.filter(x=>x.id!==queued.id)};
                return old;
            }
            if(checked===material.checked||old.conflicts.some(x=>packingConflict(x,row,material)))return old;
            return {...old,queue:[...old.queue,{id:randomOperationId(),grant:material.grant,
                checked,event_id:row.id,item:material.name,day:row.day,title:row.title+' · '+material.name,sent:false}]};
        },expected);
    }
    function structuredConflict(op,row,line){
        return !!line.grant&&op.grant===line.grant||
            op.structured_kind===row.kind&&op.structured_id===row.id&&op.material_id===line.material_id;
    }
    function structuredEditable(row,line,queued,conflict,live,now=Date.now()){
        return !!line.grant&&row.status==='active'&&!conflict&&
            (!queued||queued.sent===false)&&row.day>=live&&row.day<=dayPlus(live,1)&&Date.parse(row.at)>now;
    }
    async function packStructured(row,line,checked){
        const expected=generation;
        await edit(old=>{
            if(!old||old.user.role!=='child'||old.user.id!==me?.id||!fresh(old.window)||typeof checked!=='boolean')throw Error('Expired');
            const current=(old.window.structured_checklists||[]).find(x=>x.kind===row.kind&&x.id===row.id);
            const item=current?.lines.find(x=>x.material_id===line.material_id);
            if(!item||item.grant!==line.grant)throw Error('Invalid item');
            const queued=old.queue.find(x=>x.grant===item.grant);
            const conflict=old.conflicts.some(x=>structuredConflict(x,current,item));
            if(!structuredEditable(current,item,queued,conflict,civilDay(old.window.timezone)))throw Error('Invalid item');
            if(queued){
                if(checked===item.checked)return {...old,queue:old.queue.filter(x=>x.id!==queued.id)};
                return old;
            }
            if(checked===item.checked)return old;
            return {...old,queue:[...old.queue,{id:randomOperationId(),grant:item.grant,checked,
                structured_kind:current.kind,structured_id:current.id,material_id:item.material_id,
                day:current.day,title:current.title+' · '+item.name,sent:false}]};
        },expected);
    }
    // A repeated tap or a second window may see the same old button.
    // Cancel only the exact pending ID shown when the action was offered.
    async function confirmReady(event,readiness,cancelId=get()?.queue.find(x=>x.grant===readiness.grant)?.id??null){
        const expected=generation;
        await edit(old=>{
            if(!old||old.user.role!=='child'||!fresh(old.window))throw Error('Expired');
            const row=old.window.events.find(x=>x.id===event.id&&x.day===event.day);
            const state=row?.readiness?.find(x=>x.anchor===readiness.anchor);
            if(!state?.grant||state.grant!==readiness.grant||state.ready
                ||old.conflicts.some(x=>readinessConflict(x,row,state)))throw Error('Invalid readiness');
            const queued=old.queue.find(x=>x.grant===state.grant);
            if(queued){
                if(queued.sent!==false)throw Error('Already transmitted');
                if(queued.id!==cancelId)return old;
                return {...old,queue:old.queue.filter(x=>x.id!==queued.id)};
            }
            if(cancelId!==null)return old;
            if(state.day!==civilDay(old.window.timezone))throw Error('Not today');
            return {...old,queue:[...old.queue,{id:randomOperationId(),grant:state.grant,
                ready_anchor:state.anchor,event_id:row.id,event_day:row.day,day:state.day,
                title:row.title,sent:false}]};
        },expected);
    }
    async function requestReward(goal,cancelId=get()?.queue.find(x=>x.reward_id===goal.id)?.id??null){
        await edit(old=>{
            if(!old||old.user.role!=='child'||!fresh(old.window))throw Error('Expired');
            const row=(old.window.rewards||[]).find(x=>x.id===goal.id);
            const grant=row?.request_grant||row?.projected_request_grant;
            if(!grant||grant!==(goal.request_grant||goal.projected_request_grant)||row.granted||row.requested
                ||old.conflicts.some(x=>x.reward_id===row.id))throw Error('Unavailable reward');
            const queued=old.queue.find(x=>x.reward_id===row.id);
            if(queued){
                if(queued.sent!==false)throw Error('Already transmitted');
                if(queued.id!==cancelId)return old;
                return {...old,queue:old.queue.filter(x=>x.id!==queued.id)};
            }
            if(cancelId!==null)return old;
            if(rewardProgress(old,row,civilDay(old.window.timezone))<row.target)throw Error('Milestone not yet reached');
            return {...old,queue:[...old.queue,{id:randomOperationId(),grant,
                reward_id:row.id,title:row.title,day:civilDay(old.window.timezone),sent:false}]};
        });
    }
    async function addPersonal(routine,draft){
        await edit(old=>{
            if(!old||old.user.role!=='child'||!fresh(old.window))throw Error('Expired');
            const row=(old.window.personal_routines||[]).find(x=>x.id===routine.id);
            const live=civilDay(old.window.timezone);
            const title=draft.title.trim();
            if(!row?.personal_grant||row.personal_grant!==routine.personal_grant||!title||title.length>120
                ||!/^\d{4}-\d{2}-\d{2}$/.test(draft.day)||draft.day<live||draft.day<old.window.first||draft.day>old.window.last
                ||(draft.due_time!==null&&!/^(?:[01]\d|2[0-3]):[0-5]\d$/.test(draft.due_time)))throw Error('Invalid personal task');
            if(old.queue.filter(x=>x.personal).length>=30)throw Error('Too many pending personal tasks');
            return {...old,queue:[...old.queue,{id:randomOperationId(),grant:row.personal_grant,
                personal:{title,day:draft.day,due_time:draft.due_time},title,day:draft.day,sent:false}]};
        });
    }
    async function completePersonal(id,checked){
        await edit(old=>{
            const op=old?.queue.find(x=>x.id===id&&x.personal);
            if(!op||old.user.role!=='child'||op.sent!==false||!fresh(old.window)
                ||op.day!==civilDay(old.window.timezone))throw Error('Already transmitted or invalid date');
            const routine=(old.window.personal_routines||[]).find(r=>r.personal_grant===op.grant||r.personal_complete_grant===op.grant);
            if(!routine?.personal_complete_grant||!routine.personal_grant)throw Error('Personal completion unavailable');
            const {finish,...original}=op;
            const next=checked?{...original,grant:routine.personal_complete_grant,finish:true}:
                {...original,grant:routine.personal_grant};
            return {...old,queue:old.queue.map(x=>x.id===id?next:x)};
        });
    }
    async function cancelPersonal(id){
        await edit(old=>{
            const op=old?.queue.find(x=>x.id===id&&x.personal);
            if(!op||op.sent!==false||!fresh(old.window))throw Error('Already transmitted or expired');
            return {...old,queue:old.queue.filter(x=>x.id!==id)};
        });
    }
    function quarantine(window,conflicts){
        if(!conflicts.length)return window;
        const tokens=new Set(conflicts.filter(x=>!x.personal).map(x=>x.grant).filter(Boolean));
        const strip=(row,fields)=>{
            if(!fields.some(k=>tokens.has(row[k])))return row;
            return {...row,...Object.fromEntries(fields.map(k=>[k,null]))};
        };
        return {...window,structured_checklists:(window.structured_checklists||[]).map(row=>({...row,lines:row.lines.map(line=>strip(line,['grant']))})),
            tasks:window.tasks.map(x=>strip(x,['grant','checklist_grant','undo_grant'])),
            rewards:(window.rewards||[]).map(x=>strip(x,['request_grant','projected_request_grant'])),
            events:window.events.map(e=>({...e,
                material:e.material.map(m=>strip(m,['grant'])),
                readiness:(e.readiness||[]).map(s=>strip(s,['grant']))}))};
    }
    async function replayStatus(){
        try{return await api('/offline/v1/status')}
        catch(error){if([404,405].includes(error.status))return {};throw error}
    }
    async function markServerUpgrade(user,expected){
        await edit(old=>{
            if(!old||old.user.id!==user.id||!old.queue.some(x=>x.waiting!=='server_upgrade_required'))return old;
            return {...old,queue:old.queue.map(x=>({...x,waiting:'server_upgrade_required'}))};
        },expected);
    }
    async function flush(user,status=null){
        if(!user||user.role!=='child'||!paired||flushing||!generation)return false;
        flushing=true;
        const expected=generation;
        try{
            await reloadState();
            const prior=get();
            if(me!==user||marker()!==expected||!prior||prior.window.user_id!==user.id||!prior.queue.length)return false;
            const support=status??await replayStatus();
            if(me!==user||marker()!==expected)return false;
            if(support?.replay_contract!==REPLAY_CONTRACT){
                await markServerUpgrade(user,expected);
                return false;
            }
            // Reward requests must follow task operations, including across
            // batch boundaries. Keep them pending if a prerequisite is unresolved.
            const phases=[prior.queue.filter(x=>x.reward_id===undefined),prior.queue.filter(x=>x.reward_id!==undefined)];
            for(const phase of phases)for(let offset=0;offset<phase.length;offset+=100){
                if(me!==user||marker()!==expected)return;
                const ids=new Set(phase.slice(offset,offset+100).map(x=>x.id));
                const rewardPhase=phase[0].reward_id!==undefined;
                // Persist transmission intent before any network call. The same
                // IndexedDB transaction serializes cancellation across tabs.
                // A crash/ambiguous response leaves an immutable retry payload.
                const committed=await edit(old=>{
                    if(!old||old.window.user_id!==user.id)return old;
                    if(rewardPhase&&old.queue.some(x=>x.reward_id===undefined))return old;
                    return {...old,queue:old.queue.map(x=>ids.has(x.id)?{...x,sent:true,waiting:null}:x)};
                },expected);
                if(me!==user||marker()!==expected||committed?.user.id!==user.id)return;
                if(rewardPhase&&committed.queue.some(x=>x.reward_id===undefined))continue;
                const batch=committed.queue.filter(x=>ids.has(x.id));
                if(!batch.length)continue;
                let result;
                try{
                    result=await api('/offline/v1/replay-safe-v1','POST',{ops:batch.map(({id,grant,checked,steps,finish,personal})=>({id,grant,...(checked===undefined?{}:{checked}),...(steps===undefined?{}:{steps}),...(finish===undefined?{}:{finish}),...(personal===undefined?{}:{personal})}))});
                }catch(error){
                    // The server can be rolled back after the status check.
                    // Never retry through the legacy endpoint.
                    if(![404,405].includes(error.status))throw error;
                    if(me===user&&marker()===expected)await markServerUpgrade(user,expected);
                    return false;
                }
                const expectedIds=new Set(batch.map(x=>x.id));
                if(!Array.isArray(result)||result.length!==expectedIds.size||
                    result.some(x=>!x||!expectedIds.has(x.id)||!['applied','conflict','not_due','upgrade_required'].includes(x.status))||
                    new Set(result.map(x=>x.id)).size!==expectedIds.size)throw Error('Invalid sync response');
                const replies=new Map(result.map(x=>[x.id,x.status]));
                await edit(old=>{
                    if(!old||old.window.user_id!==user.id)return old;
                    const confirmed=old.queue.filter(x=>replies.get(x.id)==='applied');
                    const conflict=old.queue.filter(x=>replies.get(x.id)==='conflict');
                    const finished=new Set([...confirmed,...conflict].map(x=>x.id));
                    const taskOps=new Map(confirmed.filter(x=>x.occurrence!==undefined).map(x=>[x.occurrence,x]));
                    return {...old,queue:old.queue.filter(x=>!finished.has(x.id)).map(x=>
                            replies.has(x.id)?{...x,waiting:replies.get(x.id)}:x),
                        needsRefresh:old.needsRefresh||finished.size>0,
                        conflicts:[...old.conflicts,...conflict],
                        window:quarantine({...old.window,structured_checklists:(old.window.structured_checklists||[]).map(row=>({...row,lines:row.lines.map(line=>{
                            const op=confirmed.find(x=>x.structured_kind===row.kind&&x.structured_id===row.id&&x.material_id===line.material_id&&x.grant===line.grant);
                            return op?{...line,checked:op.checked,grant:null}:line;
                        })})),rewards:(old.window.rewards||[]).map(g=>{
                            const personal=old.window.reward_projection===1?confirmed.filter(x=>x.personal&&x.finish===true&&x.day>=g.start_day).length:0;
                            const next=personal?{...g,local_personal_progress:(g.local_personal_progress||0)+personal}:g;
                            return confirmed.some(x=>x.reward_id===g.id)?
                                {...next,requested:new Date().toISOString(),request_grant:null,projected_request_grant:null}:next;
                        }),tasks:old.window.tasks.map(x=>{const op=taskOps.get(x.id);if(!op)return x;if(op.undo)return {...x,completed_at:null,completed_by:null,grant:null,checklist_grant:null,undo_grant:null};const done=op.steps===undefined||op.finish;return {...x,steps:op.steps?x.steps.map((s,i)=>({...s,done:op.steps[i]})):x.steps,completed_at:done?new Date().toISOString():x.completed_at,completed_by:done?user.id:x.completed_by,grant:null,checklist_grant:null};}),events:old.window.events.map(e=>({...e,readiness:(e.readiness||[]).map(s=>{
                            const op=confirmed.find(x=>x.ready_anchor===s.anchor&&x.event_id===e.id&&x.event_day===e.day);
                            return op?{...s,ready:true,grant:null}:s;
                        }),material:e.material.map(m=>{const op=confirmed.find(x=>x.checked!==undefined&&x.event_id===e.id&&x.day===e.day&&x.item===m.name);return op?{...m,checked:op.checked,grant:null}:m;})}))},conflict)};
                },expected);
                if(result.some(x=>x.status==='conflict'))toast(F('sync_conflict'));
            }
            return true;
        }finally{flushing=false;runPendingUpdate();}
    }
    async function sync(){
        if(syncing||offlineMode||!me||me.scoped||document.hidden||!(me.role==='parent'||me.role==='child'&&paired))return;
        const user=me;
        syncing=true;
        try{
            const status=await replayStatus();
            if(me!==user)return;
            if(user.role==='child')try{await syncOffline()}catch{/* Retain legacy queue; retry later. */}
            const replayed=user.role==='child'&&await flush(user,status);
            if(me===user){
                await refresh(user,!!status?.request_id||replayed,status);
                if(user.role==='child'&&!offlineMode&&tab==='today'&&!modal.open)showOnlineSyncNotice();
            }
        }catch{/* Retry automatically without replaying administrative changes. */}
        finally{syncing=false;}
    }
    async function resolveConflict(id){
        const expected=generation;
        await edit(old=>{
            if(!old||old.user.role!=='child'||old.user.id!==me?.id)throw Error('Account changed');
            const conflict=old.conflicts.find(x=>x.id===id);
            if(!conflict)return old;
            // Keep the remaining conflicts and never replay or re-sign the rejected operation.
            // Legacy persisted conflicts may not have had their stale capabilities cleared.
            return {...old,window:quarantine(old.window,[conflict]),needsRefresh:true,
                conflicts:old.conflicts.filter(x=>x.id!==id)};
        },expected);
    }
    if(typeof document==='undefined'||document.documentElement?.dataset?.kotOauthCallback!=='1')window.addEventListener('storage',e=>{
        if((e.key===GEN&&e.newValue!==generation)||(e.key===null&&e.storageArea===localStorage)){
            generation=e.newValue;state=null;weatherCandidate=null;location.reload();return;
        }
        if(e.key===CHANGE)void reloadState().then(()=>{
            if(offlineMode&&me?.role==='child'&&!document.hidden&&!document.activeElement?.closest('#off-personal,#off-look,#off-timer'))offlineWindowView();
            else if(!offlineMode&&me?.role==='child'&&tab==='today')showOnlineSyncNotice();
        }).catch(()=>{});
    });
    return {load,clear,ensureAccount,get,isLocked,lockSession,captureGeneration:marker,recoveryOwner,recover,refresh,refreshAfterEdit,rememberWeather,complete,changeChecklist,pack,confirmReady,requestReward,addPersonal,completePersonal,cancelPersonal,flush,sync,resolveConflict,civilDay,fresh,project,rewardProgress,packingConflict,readinessConflict,structuredConflict,structuredEditable,packStructured,localPresentation,setPresentation,focusItems,nativeExpiry,nativePayload};
})();

// Four primary translations; the existing 30 beta languages deliberately use
// English for these new safety/freshness notices until separately reviewed.
const OFFLINE_WINDOW_NOTICE={
    en:{recoveryRequired:"Connect again as the same account to review retained changes. A child needs a new association code. To change accounts, first confirm clearing local data.",expired:'Connect to KidOnTrack to refresh the planning. Pending changes are kept on this device.',
        localLook:"Offline appearance (this device only)",localInfo:"These settings apply offline on this device. Account settings are not changed.",useAccount:"Use cached account settings",timerLocal:"Local timer",timerInfo:"Countdown on this screen only. No background alarm or server reminder change.",timerDone:"Time is up",stopTimer:"Stop timer",remOnline:"Server reminders and snooze require a connection.",
        serverUpgrade:"Connect to a compatible KidOnTrack server. Your pending changes are kept.",
        rejected:"These changes could not be synced. Check your current schedule with a parent before trying again.",discard:"Remove from this list",confirmDiscard:"Remove this change from the list? It won’t be sent again. Your schedule will stay as it is.",hidden:"Some changes need review. Reconnect to see the details.",clearSaved:"Remove the saved schedule from this device? You’ll need a connection to download it again.",clearPending:"Clear local data? Pending and rejected changes on this device will be lost.",finish:"Mark task done",undo:"Undo task completion",steps:"Checklist changes",packOn:"Check equipment",packOff:"Uncheck equipment",prepare:"Confirm preparation",depart:"Confirm departure",reward:"Request reward",personal:"Create personal task",personalDone:"Create and complete personal task",unknown:"Change",checked:"checked",
        until:'Planning available through',confirmed:'Pending changes can be undone before sending. You can uncheck your own completed task today if the planning allows it.',
        projected:'Provisional progress — checked by the server on synchronization.',covered:'Already done during this custody period.',conflict:'Changes needing review',dismiss:'Dismiss reviewed conflicts',upgrade:'Update KidOnTrack before retrying these changes.',later:'Some changes await the correct server date.'},
    fr:{recoveryRequired:"Reconnecte-toi au même compte pour vérifier les modifications conservées. Un enfant doit utiliser un nouveau code d’association. Pour changer de compte, confirme d’abord l’effacement local.",expired:'Connecte-toi à KidOnTrack pour actualiser le planning. Les modifications en attente sont conservées sur cet appareil.',
        localLook:"Apparence hors connexion (cet appareil uniquement)",localInfo:"Ces réglages s’appliquent hors connexion sur cet appareil. Les paramètres du compte ne changent pas.",useAccount:"Utiliser les paramètres du compte en cache",timerLocal:"Minuteur local",timerInfo:"Compte à rebours sur cet écran uniquement. Pas d’alarme en arrière-plan ni de modification des rappels serveur.",timerDone:"Temps écoulé",stopTimer:"Arrêter le minuteur",remOnline:"Les rappels serveur et leur report nécessitent une connexion.",
        serverUpgrade:"Connecte-toi à un serveur KidOnTrack compatible. Tes modifications en attente sont conservées.",
        rejected:"Ces modifications n’ont pas pu être synchronisées. Vérifie ton planning avec un parent avant de réessayer.",discard:"Retirer de la liste",confirmDiscard:"Retirer cette modification de la liste ? Elle ne sera pas renvoyée. Ton planning restera tel quel.",hidden:"Des modifications sont à vérifier. Reconnecte-toi pour voir les détails.",clearSaved:"Effacer le planning enregistré sur cet appareil ? Une connexion sera nécessaire pour le télécharger à nouveau.",clearPending:"Effacer les données locales ? Les modifications en attente et rejetées sur cet appareil seront perdues.",finish:"Valider la tâche",undo:"Annuler la validation",steps:"Modifier la checklist",packOn:"Cocher le matériel",packOff:"Décocher le matériel",prepare:"Confirmer la préparation",depart:"Confirmer le départ",reward:"Demander la récompense",personal:"Créer une tâche personnelle",personalDone:"Créer et terminer une tâche personnelle",unknown:"Modification",checked:"cochées",
        until:'Planning disponible jusqu’au',confirmed:'Les modifications en attente peuvent être annulées avant leur envoi. Tu peux décocher une tâche que tu as terminée aujourd’hui si le planning le permet.',
        projected:'Progression provisoire — vérifiée par le serveur à la synchronisation.',covered:'Déjà fait pendant cette période de garde.',conflict:'Modifications à vérifier',dismiss:'Effacer les conflits après vérification',upgrade:'Actualise KidOnTrack avant de réessayer ces modifications.',later:'Certaines modifications attendent la date correcte du serveur.'},
    nl:{recoveryRequired:"Verbind opnieuw met hetzelfde account om bewaarde wijzigingen te controleren. Een kind heeft een nieuwe koppelcode nodig. Bevestig eerst het wissen van lokale gegevens om van account te veranderen.",expired:'Maak verbinding met KidOnTrack om de planning te vernieuwen. Wijzigingen in afwachting blijven op dit apparaat.',
        localLook:"Offline uiterlijk (alleen dit apparaat)",localInfo:"Deze instellingen gelden offline op dit apparaat. De accountinstellingen veranderen niet.",useAccount:"Accountinstellingen uit de cache gebruiken",timerLocal:"Lokale timer",timerInfo:"Aftellen op dit scherm. Geen achtergrondalarm of wijziging van serverherinneringen.",timerDone:"Tijd verstreken",stopTimer:"Timer stoppen",remOnline:"Serverherinneringen en uitstel vereisen een verbinding.",
        serverUpgrade:"Maak verbinding met een compatibele KidOnTrack-server. Je wachtende wijzigingen blijven bewaard.",
        rejected:"Deze wijzigingen konden niet worden gesynchroniseerd. Bekijk je planning samen met een ouder voordat je het opnieuw probeert.",discard:"Uit de lijst verwijderen",confirmDiscard:"Deze wijziging uit de lijst verwijderen? Ze wordt niet opnieuw verstuurd. Je planning blijft hetzelfde.",hidden:"Sommige wijzigingen moeten worden gecontroleerd. Maak verbinding om de details te zien.",clearSaved:"De opgeslagen planning van dit apparaat verwijderen? Om de planning opnieuw te downloaden is een verbinding nodig.",clearPending:"Lokale gegevens wissen? Wachtende en afgewezen wijzigingen op dit apparaat gaan verloren.",finish:"Taak voltooien",undo:"Voltooiing ongedaan maken",steps:"Checklist wijzigen",packOn:"Materiaal aanvinken",packOff:"Materiaal uitvinken",prepare:"Voorbereiding bevestigen",depart:"Vertrek bevestigen",reward:"Beloning aanvragen",personal:"Persoonlijke taak maken",personalDone:"Persoonlijke taak maken en voltooien",unknown:"Wijziging",checked:"aangevinkt",
        until:'Planning beschikbaar tot en met',confirmed:'Wijzigingen in afwachting kunnen vóór verzending worden teruggedraaid. Je kunt een taak die je vandaag hebt voltooid uitvinken als de planning dat toestaat.',
        projected:'Voorlopige voortgang — de server controleert die bij synchronisatie.',covered:'Al gedaan tijdens deze verblijfsperiode.',conflict:'Wijzigingen controleren',dismiss:'Gecontroleerde conflicten sluiten',upgrade:'Werk KidOnTrack bij voordat je deze wijzigingen opnieuw probeert.',later:'Sommige wijzigingen wachten op de juiste serverdatum.'},
    de:{recoveryRequired:"Verbinde dich erneut mit demselben Konto, um gespeicherte Änderungen zu prüfen. Ein Kind benötigt einen neuen Kopplungscode. Bestätige zuerst das Löschen lokaler Daten, um das Konto zu wechseln.",expired:'Verbinde dich mit KidOnTrack, um den Plan zu aktualisieren. Ausstehende Änderungen bleiben auf diesem Gerät.',
        localLook:"Offline-Darstellung (nur dieses Gerät)",localInfo:"Diese Einstellungen gelten offline auf diesem Gerät. Die Kontoeinstellungen ändern sich nicht.",useAccount:"Gespeicherte Kontoeinstellungen verwenden",timerLocal:"Lokaler Timer",timerInfo:"Countdown nur auf diesem Bildschirm. Kein Hintergrundalarm und keine Änderung der Server-Erinnerungen.",timerDone:"Zeit abgelaufen",stopTimer:"Timer stoppen",remOnline:"Server-Erinnerungen und Verschieben benötigen eine Verbindung.",
        serverUpgrade:"Verbinde dich mit einem kompatiblen KidOnTrack-Server. Deine ausstehenden Änderungen bleiben erhalten.",
        rejected:"Diese Änderungen konnten nicht synchronisiert werden. Prüfe deinen Plan mit einem Elternteil, bevor du es erneut versuchst.",discard:"Aus der Liste entfernen",confirmDiscard:"Diese Änderung aus der Liste entfernen? Sie wird nicht erneut gesendet. Dein Plan bleibt unverändert.",hidden:"Einige Änderungen müssen geprüft werden. Verbinde dich, um Details zu sehen.",clearSaved:"Den gespeicherten Plan auf diesem Gerät löschen? Zum erneuten Herunterladen ist eine Verbindung erforderlich.",clearPending:"Lokale Daten löschen? Ausstehende und abgelehnte Änderungen auf diesem Gerät gehen verloren.",finish:"Aufgabe erledigen",undo:"Erledigung rückgängig machen",steps:"Checkliste ändern",packOn:"Material abhaken",packOff:"Material abwählen",prepare:"Vorbereitung bestätigen",depart:"Abfahrt bestätigen",reward:"Belohnung anfragen",personal:"Persönliche Aufgabe erstellen",personalDone:"Persönliche Aufgabe erstellen und erledigen",unknown:"Änderung",checked:"abgehakt",
        until:'Plan verfügbar bis',confirmed:'Ausstehende Änderungen können vor dem Senden rückgängig gemacht werden. Du kannst eine heute selbst erledigte Aufgabe abwählen, wenn der Plan dies erlaubt.',
        projected:'Vorläufiger Fortschritt — der Server prüft ihn bei der Synchronisierung.',covered:'In diesem Betreuungszeitraum bereits erledigt.',conflict:'Änderungen prüfen',dismiss:'Geprüfte Konflikte ausblenden',upgrade:'Aktualisiere KidOnTrack, bevor du diese Änderungen erneut versuchst.',later:'Einige Änderungen warten auf das richtige Serverdatum.'}
};
function conflictIntent(op,label){
    if(op.personal)return label[op.finish?'personalDone':'personal'];
    if(op.undo)return label.undo;
    if(op.reward_id!==undefined)return label.reward;
    if(op.ready_anchor)return label[op.ready_anchor==='preparation'?'prepare':'depart'];
    if(typeof op.checked==='boolean')return label[op.checked?'packOn':'packOff'];
    if(Array.isArray(op.steps))return label.steps+' · '+op.steps.filter(Boolean).length+'/'+op.steps.length+' '+label.checked+
        (op.finish?' · '+label.finish:'');
    if(op.completed===false)return label.undo;
    if(op.occurrence!==undefined||op.completed===true)return label.finish;
    return label.unknown;
}
function conflictMarkup(conflicts,label,details=true,legacy=false){
    if(!conflicts.length)return '';
    return '<section class="card"><h2>'+esc(label.conflict)+' · '+conflicts.length+'</h2>'+
        (details?'<p class="muted">'+esc(label.rejected)+'</p>'+
            conflicts.map(x=>'<article class="task"><p><strong>'+esc(x.title)+'</strong> · '+esc(fmt(x.day))+'</p>'+
                '<p class="muted">'+esc(conflictIntent(x,label))+'</p>'+
                '<button class="danger" data-'+(legacy?'legacy':'sync')+'-conflict="'+esc(x.id)+'" aria-label="'+
                    esc(label.discard+' · '+x.title+' · '+fmt(x.day)+' · '+conflictIntent(x,label))+'">'+esc(label.discard)+'</button></article>').join(''):
            '<p>'+esc(label.hidden)+'</p>')+'</section>';
}
function bindConflictReview(root,redraw,label){
    root.querySelectorAll('[data-sync-conflict],[data-legacy-conflict]').forEach(button=>button.onclick=async()=>{
        if(!await confirmAction(button,label.confirmDiscard,label.discard,true))return;
        button.disabled=true;
        try{
            if(button.dataset.syncConflict!==undefined)await OfflineWindow.resolveConflict(button.dataset.syncConflict);
            else resolveLegacyConflict(button.dataset.legacyConflict);
            redraw();
        }catch{button.disabled=false;toast(F('offline_storage_error'))}
    });
}
function confirmLocalClear(source){
    const saved=OfflineWindow.get(),legacy=legacyRecord()?.value;
    const pending=(saved?.queue.length||0)+(saved?.conflicts.length||0)+(legacy?.queue.length||0)+(legacy?.legacy_conflicts?.length||0);
    const label=OFFLINE_WINDOW_NOTICE[language]||OFFLINE_WINDOW_NOTICE.en;
    return confirmAction(source,pending?label.clearPending:label.clearSaved,F('clear_local'),true);
}
function syncNotice(saved,label){
    if(!saved)return '';
    const pending=saved.queue||[],conflicts=saved.conflicts||[];
    return (pending.length?'<section class="card"><p>'+pending.length+' '+esc(F('pending_sync'))+'</p>'+
        (pending.some(x=>x.waiting==='upgrade_required')?'<p>'+esc(label.upgrade)+'</p>':'')+
        (pending.some(x=>x.waiting==='server_upgrade_required')?'<p>'+esc(label.serverUpgrade)+'</p>':'')+
        (pending.some(x=>x.waiting==='not_due')?'<p>'+esc(label.later)+'</p>':'')+'</section>':'')+
        conflictMarkup(conflicts,label);
}
function showOnlineSyncNotice(){
    if(!me||me.role!=='child'||offlineMode||tab!=='today')return;
    const saved=OfflineWindow.get();
    const old=$('#online-sync-notice');
    const html=(saved?.user.id===me.id?syncNotice(saved,OFFLINE_WINDOW_NOTICE[language]||OFFLINE_WINDOW_NOTICE.en):'')+legacyNotice();
    if(!html){old?.remove();return;}
    const section=document.createElement('div');
    section.id='online-sync-notice';section.innerHTML=html;
    // Keep a pending review attached when a periodic refresh changed nothing.
    if(old?.isEqualNode(section))return;
    old?.remove();
    main.querySelector('.hero')?.after(section);
    bindConflictReview(section,showOnlineSyncNotice,OFFLINE_WINDOW_NOTICE[language]||OFFLINE_WINDOW_NOTICE.en);
}
function updateOfflineTimer(){
    const node=$('#off-timer-value');
    if(!node||!offlineMode)return;
    const saved=OfflineWindow.get(),label=OFFLINE_WINDOW_NOTICE[language]||OFFLINE_WINDOW_NOTICE.en;
    if(!saved||!OfflineWindow.fresh(saved.window)){node.textContent='';return;}
    const target=OfflineWindow.localPresentation(saved).timer;
    const seconds=Math.max(0,Math.ceil((target-Date.now())/1000));
    node.textContent=!target?'—':seconds?String(Math.floor(seconds/60)).padStart(2,'0')+':'+String(seconds%60).padStart(2,'0'):label.timerDone;
}
function offlineWindowView(){
    const saved=OfflineWindow.get();
    if(!saved||saved.user.role!=='child')return false;
    offlineMode=true;me=saved.user;
    const w=saved.window, label=OFFLINE_WINDOW_NOTICE[language]||OFFLINE_WINDOW_NOTICE.en;
    const legacy=legacyRecord()?.value,legacyPending=legacy?.user.id===saved.user.id?legacy:null;
    const live=OfflineWindow.civilDay(w.timezone),fresh=OfflineWindow.fresh(w);
    const presentation=OfflineWindow.localPresentation(saved);
    applyOptions(fresh?presentation.appearance:{animations:true});
    document.body.classList.add('child-mode');
    useProfile(fresh?(w.display_profile??saved.user.display_profile):'default');
    main.dataset.offlineDay=live;main.dataset.offlineFresh=String(fresh);
    today=live;$('#header').hidden=true;
    const dates=Array.from({length:30},(_,i)=>dayPlus(w.first,i));
    const agendaDay=dates.includes(offlineSelectedDay)?offlineSelectedDay:(dates.includes(dayPlus(live,1))?dayPlus(live,1):live);
    const agenda=w.events.filter(e=>e.day===agendaDay);
    const packing=agenda.flatMap(e=>e.material.map(m=>({event:e,material:m,queued:saved.queue.find(x=>x.grant===m.grant),conflict:saved.conflicts.some(x=>OfflineWindow.packingConflict(x,e,m))})));
    const structured=(w.structured_checklists||[]).filter(row=>row.day===agendaDay);
    const structuredLines=[];
    const structuredMarkup=(w.structured_checklists_limited?'<p class="error">'+esc(F('structured_offline_limit'))+'</p>':'')+structured.map(row=>{
        return '<article class="note"><h3>'+esc(row.title)+' · '+esc(row.model_name)+'</h3>'+
            '<p>'+esc(planClock(row.at))+' · '+esc(F(row.kind==='event'?'event_checklists':'transfer_checklists'))+'</p>'+
            (row.status==='conflict'?'<p class="error">'+esc(F('transfer_stale'))+'</p>':'')+
            row.lines.map(line=>{
                const queued=saved.queue.find(x=>x.grant===line.grant);
                const conflict=saved.conflicts.some(x=>OfflineWindow.structuredConflict(x,row,line));
                const index=structuredLines.push({row,line})-1;
                return '<label class="plan-pack"><input type="checkbox" data-off-structured="'+index+'" '+
                    ((queued?.checked??line.checked)?'checked ':'')+
                    (!OfflineWindow.structuredEditable(row,line,queued,conflict,live)?'disabled ':'')+'> '+
                    esc(line.quantity+' × '+line.name+(line.category?' · '+line.category:'')+(line.usage?' · '+F('material_usage_'+line.usage):''))+'</label>';
            }).join('')+'</article>';
    }).join('');
    const queue=new Map(saved.queue.filter(x=>x.occurrence!==undefined).map(x=>[x.occurrence,x]));
    const conflicts=new Set(saved.conflicts.map(x=>x.occurrence));
    const projection=OfflineWindow.project(saved,live);
    const covered=w.tasks.filter(x=>x.day===live&&projection.covered.has(x.id));
    const items=w.tasks.filter(x=>x.day===live&&(!projection.covered.has(x.id)||queue.has(x.id)||conflicts.has(x.id)));
    const taskDone=item=>projection.done.has(item.id);
    const shown=OfflineWindow.focusItems(items,taskDone,presentation.focus);
    const taskLocked=item=>projection.covered.has(item.id)||(!!item.completed_at&&!item.undo_grant)||conflicts.has(item.id)||(queue.has(item.id)&&queue.get(item.id).sent!==false);
    const stepStates=item=>queue.get(item.id)?.steps??(item.steps||[]).map(s=>s.done);
    const readiness=w.events.flatMap(event=>(event.readiness||[]).map(state=>({event,state,
        queued:saved.queue.find(x=>x.grant===state.grant),
        conflict:saved.conflicts.some(x=>OfflineWindow.readinessConflict(x,event,state))}))).filter(x=>x.state.day===live||x.queued);
    const previousBag=main.querySelector('.departure-bag[open]');
    const readinessMarkup=readiness.length?'<section class="card"><h2>'+esc(F('next_departure'))+'</h2>'+
        readiness.map(({event,state,queued,conflict},i)=>'<label class="task row"><input type="checkbox" data-off-ready="'+i+'" '+
            (state.ready||queued?'checked ':'')+(!state.grant||state.ready||conflict||queued&&queued.sent!==false||
            !queued&&state.day!==live?'disabled ':'')+'><span class="grow">'+esc(freeTextLabel(event))+' · '+
            esc(F(state.anchor==='preparation'?'ready':'departed'))+' · '+esc(planClock(state.at))+'</span></label>').join('')+'</section>':'';
    const pendingPersonal=saved.queue.filter(x=>x.personal);
    const personalRoutines=w.personal_routines||[];
    const personalForm=personalRoutines.length?
        '<section class="card"><h2>'+esc(tr('Ma nouvelle tâche'))+'</h2><form id="off-personal">'+
        '<label for="off-title">'+esc(tr('À faire'))+'</label><input id="off-title" name="title" maxlength="120" required>'+
        '<label for="off-routine">'+esc(tr('Routine'))+'</label><select id="off-routine" name="routine_id">'+
        personalRoutines.map(r=>'<option value="'+r.id+'">'+esc(routineLabel(r))+'</option>').join('')+'</select>'+
        '<label for="off-personal-day">'+esc(tr('Date'))+'</label><input id="off-personal-day" type="date" name="day" min="'+esc(live)+'" max="'+esc(w.last)+'" value="'+esc(live)+'" required>'+
        '<label for="off-personal-time">'+esc(tr('Heure limite'))+'</label><input id="off-personal-time" type="time" name="due_time">'+
        '<button type="submit">'+esc(tr('Enregistrer'))+'</button></form>'+
        pendingPersonal.map(x=>{
            const routine=personalRoutines.find(r=>r.personal_grant===x.grant||r.personal_complete_grant===x.grant);
            const locked=x.sent!==false||x.day!==live||!routine?.personal_complete_grant;
            return '<div class="task"><label class="row"><input type="checkbox" data-off-personal-finish="'+esc(x.id)+'" '+
                (x.finish?'checked ':'')+(locked?'disabled ':'')+'><span class="grow">'+taskPeriod(routine)+
                '<span class="offline-title">'+esc(x.title)+' · '+esc(fmt(x.day))+' · '+esc(F('pending_sync'))+'</span></span></label>'+
                (x.sent===false?' <button class="secondary" data-off-personal-cancel="'+esc(x.id)+'">'+esc(tr('Annuler'))+'</button>':'')+'</div>';
        }).join('')+'</section>':'';
    const rewardMarkup=(w.rewards||[]).map(g=>{
        const pending=saved.queue.find(x=>x.reward_id===g.id),conflict=saved.conflicts.some(x=>x.reward_id===g.id);
        const projected=OfflineWindow.rewardProgress(saved,g,live,projection);
        const action=(g.request_grant||g.projected_request_grant)&&!g.requested&&!g.granted&&!conflict&&
            (pending?pending.sent===false:projected>=g.target);
        return '<article><p>'+esc(g.title)+'</p>'+progress(projected,g.target)+
            (projected!==g.progress?'<p class="muted">'+esc(label.projected)+'</p>':'')+
            (g.granted?'<p>'+esc(F('reward_granted'))+'</p>':g.requested?'<p>'+esc(F('reward_requested'))+'</p>':pending?'<p>'+esc(F('pending_sync'))+'</p>':'')+
            (action?'<button data-off-reward="'+g.id+'">'+esc(pending?tr('Annuler'):F('reward_request'))+'</button>':'')+'</article>';
    }).join('');
    const toolsMarkup='<section class="card"><h2>'+esc(label.timerLocal)+'</h2>'+
        '<p class="big" id="off-timer-value" aria-live="off"></p>'+
        '<form id="off-timer"><label for="off-timer-minutes">'+esc(F('minutes'))+'</label>'+
        '<input id="off-timer-minutes" type="number" min="1" max="120" step="1" value="10" required>'+
        '<button>'+esc(F('start_timer'))+'</button></form><button class="secondary" id="off-timer-stop">'+esc(label.stopTimer)+'</button>'+
        '<p class="muted">'+esc(label.timerInfo)+' '+esc(label.remOnline)+'</p></section>'+
        '<section class="card"><h2>'+esc(label.localLook)+'</h2><p class="muted">'+esc(label.localInfo)+'</p>'+
        '<form id="off-look"><label for="off-palette">'+esc(F('palette'))+'</label><select id="off-palette" name="palette">'+
        ['mint','ocean','sunset','lavender','berry','forest'].map(x=>'<option value="'+x+'" '+(x===presentation.appearance.palette?'selected':'')+'>'+esc(F(x))+'</option>').join('')+'</select>'+
        ['sound','animations','large_text','encouragements'].map(k=>'<label class="plan-pack"><input type="checkbox" name="'+k+'" '+(presentation.appearance[k]?'checked':'')+'>'+esc(F(k))+'</label>').join('')+
        '<button>'+esc(F('save'))+'</button></form><div class="actions"><button class="secondary" id="off-look-reset">'+esc(label.useAccount)+'</button>'+
        '<button class="secondary" id="off-theme">'+esc(tr('Changer le thème'))+'</button></div></section>';
    const base=hero('KidOnTrack',F('offline'),fresh?label.until+' '+fmt(w.last):label.expired,
        fresh&&saved.weatherDay===live?weatherMarkup(saved.weather,true):'');
    main.innerHTML=base+'<section class="card"><p>'+saved.queue.length+' '+esc(F('pending_sync'))+'</p>'+
        (saved.queue.some(x=>x.waiting==='upgrade_required')?'<p>'+esc(label.upgrade)+'</p>':'')+
        (saved.queue.some(x=>x.waiting==='server_upgrade_required')?'<p>'+esc(label.serverUpgrade)+'</p>':'')+
        (saved.queue.some(x=>x.waiting==='not_due')?'<p>'+esc(label.later)+'</p>':'')+
        '<div class="actions"><button id="off-reconnect">'+esc(F('reconnect'))+'</button><button class="secondary" id="off-clear">'+esc(F('clear_local'))+'</button></div></section>'+
        (w.manual_text_limited?'<p class="error">'+esc(F('task_text_offline_limit'))+'</p>':'')+
        (fresh?'<section class="card"><h2>'+esc(tr('Aujourd’hui'))+'</h2><p>'+esc(fmt(live))+'</p>'+
            '<div class="row between"><p>'+items.filter(taskDone).length+' / '+items.length+'</p><button class="secondary" id="off-focus">'+esc(tr(presentation.focus?'Toutes les tâches':'Mode focus'))+'</button></div>'+
            (presentation.focus&&!shown.length?'<p>'+esc(tr('Tout est terminé pour aujourd’hui.'))+'</p>':'')+
            shown.map(item=>'<article><label class="task row"><input type="checkbox" data-off-window="'+item.id+'" '+(taskDone(item)?'checked ':'')+
                (!(item.grant||item.checklist_grant||item.undo_grant)||taskLocked(item)||(!item.completed_at&&!stepStates(item).every(Boolean))?'disabled ':'')+'>'+taskIcon(item)+'<span class="grow">'+taskPeriod(item)+'<span class="offline-title">'+esc(taskTitle(item))+'</span>'+
                '</span><span>'+esc(item.due_time||'')+'</span></label>'+
                (taskDescription(item)?'<p class="muted">'+esc(taskDescription(item))+'</p>':'')+
                (item.steps||[]).map((step,i)=>'<label class="plan-pack"><input type="checkbox" data-off-step="'+item.id+'" data-step-index="'+i+'" '+
                (stepStates(item)[i]?'checked ':'')+(!item.checklist_grant||item.completed_at||taskLocked(item)?'disabled ':'')+'> '+esc(taskStep(item,step.step))+'</label>').join('')+'</article>').join('')+
            (covered.length?'<p class="muted">'+esc(label.covered)+' '+covered.map(x=>taskPeriod(x)+' '+esc(taskTitle(x))).join(' · ')+'</p>':'')+
            '<p class="muted">'+esc(label.confirmed)+'</p></section>'+'<div id="offline-departure-bag"></div>'+readinessMarkup+
            '<section class="card"><h2>'+esc(tr('Agenda'))+'</h2><label for="off-day">'+esc(F('offline_choose_day'))+'</label><select id="off-day">'+
            dates.map(d=>'<option value="'+esc(d)+'" '+(d===agendaDay?'selected':'')+'>'+esc(fmt(d))+'</option>').join('')+'</select>'+
            (agenda.length?agenda.map(e=>'<p><strong>'+esc(freeTextLabel(e))+'</strong><br><span class="muted">'+esc(fmt(e.day))+' · '+esc(planClock(e.start))+'–'+esc(planClock(e.end))+'</span></p>').join(''):'<p class="muted">'+esc(F('no_events'))+'</p>')+'</section>'+
            '<section class="card"><h2>'+esc(F('material'))+' · '+esc(fmt(agendaDay))+'</h2>'+
            packingProgressMarkup(packing.map(({material,queued})=>({checked:queued?.checked??material.checked})))+'<ul>'+
            packing.map(({event,material,queued,conflict},i)=>'<li><label class="plan-pack"><input type="checkbox" data-off-pack="'+i+'" '+((queued?.checked??material.checked)?'checked ':'')+(!material.grant||(queued&&queued.sent!==false)||conflict||event.day>dayPlus(live,1)?'disabled ':'')+'> '+esc(material.name)+'</label></li>').join('')+'</ul></section>'+
            (structuredMarkup?'<section class="card"><h2>'+esc(F('structured_packing_models'))+'</h2>'+structuredMarkup+'</section>':'')+
            '<section class="card"><h2>'+esc(F('rewards'))+'</h2>'+ rewardMarkup+'</section>'+personalForm+toolsMarkup:'')+
        conflictMarkup(saved.conflicts,label,fresh)+
        (legacyPending?.queue.length?'<section class="card"><p>'+legacyPending.queue.length+' '+esc(F('pending_sync'))+'</p></section>':'')+
        conflictMarkup(legacyPending?.legacy_conflicts||[],label,false,true);
    $('#off-reconnect').onclick=()=>location.reload();
    $('#off-clear').onclick=async e=>{if(await confirmLocalClear(e.currentTarget)){resetSession();loginView()}};
    if($('#off-day'))$('#off-day').onchange=e=>{offlineSelectedDay=e.target.value;offlineWindowView()};
    bindConflictReview(main,offlineWindowView,label);
    async function changePresentation(patch){
        try{await OfflineWindow.setPresentation(patch);offlineWindowView()}
        catch{toast(F('offline_storage_error'))}
    }
    if($('#off-focus'))$('#off-focus').onclick=()=>changePresentation({focus:!presentation.focus});
    if($('#off-theme'))$('#off-theme').onclick=()=>$('#theme').click();
    if($('#off-look'))$('#off-look').onsubmit=e=>{
        e.preventDefault();const data=new FormData(e.target);
        const appearance={palette:String(data.get('palette'))};
        for(const k of ['sound','animations','large_text','encouragements'])appearance[k]=data.has(k);
        void changePresentation({appearance});
    };
    if($('#off-look-reset'))$('#off-look-reset').onclick=()=>changePresentation({appearance:null});
    if($('#off-timer'))$('#off-timer').onsubmit=e=>{
        e.preventDefault();void changePresentation({timerMinutes:Number($('#off-timer-minutes').value)});
    };
    if($('#off-timer-stop'))$('#off-timer-stop').onclick=()=>changePresentation({timerMinutes:0});
    updateOfflineTimer();
    if($('#off-personal'))$('#off-personal').onsubmit=async e=>{
        e.preventDefault();
        const form=e.target,submit=form.querySelector('button[type=submit]'),data=new FormData(form);
        submit.disabled=true;
        const routine=personalRoutines.find(r=>r.id===Number(data.get('routine_id')));
        try{await OfflineWindow.addPersonal(routine,{title:String(data.get('title')),day:String(data.get('day')),due_time:data.get('due_time')||null});offlineWindowView()}
        catch{submit.disabled=false;toast(F('offline_storage_error'))}
    };
    main.querySelectorAll('[data-off-personal-finish]').forEach(input=>input.onchange=async()=>{
        input.disabled=true;
        try{await OfflineWindow.completePersonal(input.dataset.offPersonalFinish,input.checked);offlineWindowView()}
        catch{offlineWindowView();toast(F('offline_storage_error'))}
    });
    main.querySelectorAll('[data-off-personal-cancel]').forEach(button=>button.onclick=async()=>{
        try{await OfflineWindow.cancelPersonal(button.dataset.offPersonalCancel);offlineWindowView()}
        catch{offlineWindowView();toast(F('offline_storage_error'))}
    });
    main.querySelectorAll('[data-off-reward]').forEach(button=>button.onclick=async()=>{
        const goal=w.rewards.find(g=>g.id===Number(button.dataset.offReward));
        const pending=saved.queue.find(x=>x.reward_id===goal.id);
        button.disabled=true;
        try{await OfflineWindow.requestReward(goal,pending?.id??null);offlineWindowView()}
        catch{offlineWindowView();toast(F('offline_storage_error'))}
    });
    main.querySelectorAll('[data-off-window]').forEach(input=>input.onchange=async()=>{
        input.disabled=true;
        const item=items.find(x=>x.id===Number(input.dataset.offWindow));
        try{await OfflineWindow.complete(item,input.checked);if(input.checked&&OfflineWindow.project(OfflineWindow.get(),live).done.has(item.id))soundDone();offlineWindowView();}
        catch{offlineWindowView();toast(F('offline_storage_error'))}
    });
    main.querySelectorAll('[data-off-step]').forEach(input=>input.onchange=async()=>{
        input.disabled=true;
        const item=items.find(x=>x.id===Number(input.dataset.offStep));
        try{await OfflineWindow.changeChecklist(item,Number(input.dataset.stepIndex),input.checked);offlineWindowView()}
        catch{offlineWindowView();toast(F('offline_storage_error'))}
    });
    main.querySelectorAll('[data-off-ready]').forEach(input=>input.onchange=async()=>{
        input.disabled=true;
        const {event,state,queued}=readiness[Number(input.dataset.offReady)];
        try{await OfflineWindow.confirmReady(event,state,queued?.id??null);offlineWindowView()}
        catch{offlineWindowView();toast(F('offline_storage_error'))}
    });
    main.querySelectorAll('[data-off-structured]').forEach(input=>input.onchange=async()=>{
        input.disabled=true;
        const {row,line}=structuredLines[Number(input.dataset.offStructured)];
        try{await OfflineWindow.packStructured(row,line,input.checked);offlineWindowView()}
        catch{offlineWindowView();toast(F('offline_storage_error'))}
    });
    main.querySelectorAll('[data-off-pack]').forEach(input=>input.onchange=async()=>{
        input.disabled=true;
        const {event,material}=packing[Number(input.dataset.offPack)];
        try{await OfflineWindow.pack(event,material,input.checked);offlineWindowView()}
        catch{offlineWindowView();toast(F('offline_storage_error'))}
    });
    if(fresh){
        const next=w.events.filter(e=>Date.parse(e.departure)>Date.now()&&!['holiday','public_holiday'].includes(e.kind)
            &&!(e.readiness||[]).some(s=>s.anchor==='departure'&&s.ready)
            &&!saved.queue.some(x=>x.ready_anchor==='departure'&&x.event_id===e.id&&x.event_day===e.day)).sort((a,b)=>a.departure.localeCompare(b.departure))[0];
        if(next){
            const slot=$('#offline-departure-bag');
            const list=(w.structured_checklists||[]).find(row=>row.kind==='event'&&row.event_id===next.id&&row.event_day===next.day);
            if(next.material.length||list){
                slot.className='card';
                slot.innerHTML='<h2>'+esc(F('next_departure'))+'</h2><p>'+esc(freeTextLabel(next))+' · '+esc(planClock(next.departure))+'</p><div class="departure-gear"></div>';
                mountDepartureBag(slot.querySelector('.departure-gear'),next,list,previousBag,saved);
                if(w.structured_checklists_limited)slot.insertAdjacentHTML('beforeend','<p class="error">'+esc(F('structured_offline_limit'))+'</p>');
            }
        }
        sendNative(OfflineWindow.nativePayload(items.filter(taskDone).length,items.length,next?Date.parse(next.departure):0,language,w.timezone,live,Date.parse(w.expires_at)));
    }else sendNative({type:'clear'});
    return true;
}
let checkingOffline=false;
async function checkOfflineConnection(){
    if(!offlineMode||me?.role==='parent'||document.hidden||checkingOffline)return;
    checkingOffline=true;
    const current=apiGuard();
    const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),5000);
    try{
        const r=await fetch('/api/me',{cache:'no-store',headers:{'X-KidOnTrack':'1'},signal:controller.signal});
        current();
        if(r.status===401)await sessionExpired();
        else if(r.ok)location.reload();
    }catch{/* Wi-Fi may be connected while the family server is powered off. */}
    finally{clearTimeout(timer);checkingOffline=false;}
}
// OAuth callback imports the storage barrier, not dashboard timers.
if(document.documentElement?.dataset?.kotOauthCallback!=='1'){
setInterval(checkOfflineConnection,30000);
setInterval(updateOfflineTimer,1000);
document.addEventListener('visibilitychange',checkOfflineConnection);

setInterval(()=>void OfflineWindow.sync(),30000);
document.addEventListener('visibilitychange',()=>void OfflineWindow.sync());
window.addEventListener('online',()=>void OfflineWindow.sync());

setInterval(()=>{
    if(offlineMode&&me?.role==='child'&&!document.hidden){
        const saved=OfflineWindow.get();
        if(saved&&(main.dataset.offlineDay!==OfflineWindow.civilDay(saved.window.timezone)||
            main.dataset.offlineFresh!==String(OfflineWindow.fresh(saved.window))))offlineWindowView();
    }
},15000);
}
