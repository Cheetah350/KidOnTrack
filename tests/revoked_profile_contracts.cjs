'use strict';
// Exact production fragments with deterministic, transactional storage doubles.
// No browser, native Keychain, network or real IndexedDB acceptance is implied.
async function run(windowSource,legacySource,appSource){
    let passed=0;
    function check(ok,msg){if(!ok)throw Error(msg);}
    function equal(a,b,msg){check(JSON.stringify(a)===JSON.stringify(b),msg);}
    async function rejects(fn,msg){let failed=false;try{await fn();}catch{failed=true;}check(failed,msg);}
    const clone=x=>x==null?x:JSON.parse(JSON.stringify(x));
    const later=fn=>Promise.resolve().then(fn);
    const GEN='kot-offline-generation',OFF='kot-offline-v2',user={id:4,role:'child'};
    const original={generation:'old',local_revision:7,user,paired:true,
        window:{protocol:1,user_id:4,role:'child',tasks:[{id:1}],events:[]},
        queue:[{id:'one',grant:'old-grant',action:'complete'}],conflicts:[{id:'two',grant:'old-grant-2'}]};
    const legacy={user,day:'2026-12-05',items:[{id:8,title:'Bag'}],agenda:[],material:[],
        queue:[{id:'three',occurrence:8}],legacy_conflicts:[]};
    const windowCode=windowSource.slice(0,windowSource.indexOf('    function civilDay('))+
        'return {load,get,edit,clear,isLocked,lockSession,recoveryOwner,recover};})();';
    const legacyCode=legacySource.slice(legacySource.indexOf('function readLegacyRecovery('),legacySource.indexOf('function ensureLegacyAccount('));
    const factory=new Function('localStorage','indexedDB','crypto','window',
        'const F=x=>x,language="en",OFFLINE_WINDOW_NOTICE={en:{recoveryRequired:"same account"}},OFF="kot-offline-v2";'+
        windowCode+legacyCode+'return {w:OfflineWindow,legacyRecord};');
    function environment(initial=original,oldLegacy=legacy){
        let data=clone(initial),sequence=0,failLocal=null,failCommit=false,beforeRead=null;
        const values=new Map([[GEN,'old']]);if(oldLegacy)values.set(OFF,JSON.stringify(oldLegacy));
        const localStorage={getItem:k=>values.has(k)?values.get(k):null,
            setItem(k,v){if(failLocal?.(k,v))throw Error('quota');values.set(k,v);},removeItem:k=>values.delete(k)};
        const db={transaction(_,mode){
            let next=clone(data),changed=false,aborted=false;
            const tx={};
            const store={get(){
                const req={};later(()=>{
                    if(aborted)return;beforeRead?.(mode,values);req.result=data===null?undefined:clone(data);req.onsuccess?.();
                    later(()=>{if(aborted)return;if(mode==='readwrite'&&failCommit){tx.error=Error('commit failure');tx.onabort?.();return;}
                        if(changed)data=next;tx.oncomplete?.();});
                });return req;
            },put(v){next=clone(v);changed=true;},delete(){next=null;changed=true;}};
            tx.objectStore=()=>store;tx.abort=()=>{aborted=true;later(()=>tx.onabort?.());};return tx;
        }};
        const indexedDB={open(){const req={result:db};later(()=>req.onsuccess?.());return req;}};
        const crypto={randomUUID:()=> '12345678-1234-4abc-8abc-'+(++sequence).toString(16).padStart(12,'0')};
        return {open:()=>factory(localStorage,indexedDB,crypto,{indexedDB:true}),values,data:()=>clone(data),
            failLocal:fn=>failLocal=fn,failCommit:v=>failCommit=v,beforeRead:fn=>beforeRead=fn};
    }
    const current=()=>{};
    for(const revoked of [false,true]){
        const e=environment(original,null),a=e.open();await a.w.load();
        if(revoked)await a.w.lockSession();
        const clearing=a.w.clear();
        check(!a.w.get()&&!a.w.isLocked(),'synchronous account barrier');
        await clearing;
        equal(e.data(),null,'confirmed clear must remove the actual record, including revoked data');
        const b=e.open();await b.w.load();check(!b.w.get(),'restart after clear');passed++;
    }
    {
        const e=environment(original,null),a=e.open();await a.w.load();
        e.beforeRead((mode,values)=>{if(mode==='readwrite')values.set(GEN,'another-account');});
        await a.w.clear();
        equal(e.data(),original,'superseded cleanup cannot delete another generation');passed++;
    }
    {
        const e=environment(original,null),a=e.open();await a.w.load();e.failCommit(true);
        await a.w.clear();
        equal(e.data(),original,'atomic abort during clear');
        const b=e.open();await b.w.load();check(!b.w.get(),'failed deletion never reopens old profile');passed++;
    }
    {
        const e=environment(),a=e.open();await a.w.load();equal(a.w.get(),original,'initial read');
        await a.w.lockSession();check(a.w.isLocked(),'locked');check(!a.w.get()&&!a.legacyRecord(),'no offline reads');
        equal(e.data(),original,'original intact');await rejects(()=>a.w.edit(x=>x),'no offline edits');
        const b=e.open();await b.w.load();check(b.w.isLocked()&&!b.w.get()&&!b.legacyRecord(),'restart remains locked');
        equal(await b.w.recoveryOwner(),user,'same owner');passed++;
        for(const [who,paired] of [[{id:5,role:'child'},true],[{id:4,role:'parent'},true],[{...user,scoped:true},true],[user,false]]){
            await rejects(()=>b.w.recover(who,paired,current),'wrong authorization');
            equal(e.data(),original,'wrong account preserves source');check(b.w.isLocked(),'wrong account stays locked');passed++;
        }
        await b.w.recover(user,true,current);
        const s=b.w.get();check(!b.w.isLocked()&&s.needsRefresh,'same account unlocked');
        equal(s.queue,[],'no replay');equal(s.conflicts.map(x=>x.id),['two','one'],'all intentions');
        check(s.conflicts.every(x=>!Object.hasOwn(x,'grant')),'old grants stripped');
        equal(s.window.tasks,[],'old planning removed');check(s.window.expires_at==='1970-01-01T00:00:00Z','inert window');
        const l=b.legacyRecord().value;equal(l.queue,[],'legacy not replayed');equal(l.legacy_conflicts.map(x=>[x.id,x.title,x.day]),[['three','Bag','2026-12-05']],'legacy preserved');passed++;
    }
    {
        const e=environment(),a=e.open();await a.w.load();await a.w.lockSession();
        e.failLocal((k,v)=>k===GEN&&!v.startsWith('revoked:'));
        await rejects(()=>a.w.recover(user,true,current),'publication interruption');
        check(a.w.isLocked()&&!a.w.get(),'locked after partial commit');
        equal(e.data().queue,[],'queue already projected');
        e.failLocal(null);const b=e.open();await b.w.load();check(b.w.isLocked()&&!b.w.get(),'partial restart');
        await b.w.recover(user,true,current);equal(b.w.get().conflicts.map(x=>x.id),['two','one'],'idempotent restart');
        equal(b.legacyRecord().value.legacy_conflicts.map(x=>x.id),['three'],'no duplicate legacy');passed++;
    }
    {
        const e=environment(),a=e.open();await a.w.load();e.failLocal((k,v)=>k===GEN&&v.startsWith('revoked:'));
        await rejects(()=>a.w.lockSession(),'local quota failure');check(a.w.isLocked()&&!a.w.get(),'memory locked');
        check(!!e.data().revocation_marker,'fallback marker durable');
        e.failLocal(null);const b=e.open();await b.w.load();check(b.w.isLocked()&&!b.w.get(),'fallback restored');
        await b.w.recover(user,true,current);equal(b.w.get().conflicts.map(x=>x.id),['two','one'],'fallback recovered');passed++;
    }
    {
        const e=environment(),a=e.open();await a.w.load();await a.w.lockSession();e.failCommit(true);
        await rejects(()=>a.w.recover(user,true,current),'transaction fails');equal(e.data(),original,'atomic abort');
        check(a.w.isLocked(),'still locked');passed++;
    }
    {
        const e=environment(original,{...legacy,user:{id:5,role:'child'}}),a=e.open();await a.w.load();await a.w.lockSession();
        await rejects(()=>a.w.recoveryOwner(),'mixed accounts');await rejects(()=>a.w.recover(user,true,current),'mixed account recovery');
        equal(e.data(),original,'mixed account preserved');passed++;
    }
    {
        const e=environment(null,legacy),a=e.open();await a.w.load();await a.w.lockSession();
        equal(await a.w.recoveryOwner(),user,'legacy only owner');await a.w.recover(user,true,current);
        check(!a.w.isLocked()&&!a.w.get(),'legacy only unlocked');equal(a.legacyRecord().value.queue,[],'legacy only no replay');passed++;
    }
    {
        const e=environment(null,null),a=e.open();await a.w.load();await a.w.lockSession();
        equal(await a.w.recoveryOwner(),null,'anonymous');await a.w.recover({id:9,role:'parent'},false,current);
        check(!a.w.isLocked()&&!a.w.get(),'empty cache does not bind owner');passed++;
    }
    {
        const e=environment({...original,queue:[...original.queue,...original.queue]},null),a=e.open();await a.w.load();await a.w.lockSession();
        await rejects(()=>a.w.recover(user,true,current),'duplicate IDs');check(a.w.isLocked(),'invalid remains locked');passed++;
    }
    {
        const e=environment(),a=e.open();await a.w.load();await a.w.lockSession();
        e.beforeRead((mode,values)=>{if(mode==='readwrite')values.set(GEN,'another-account');});
        await rejects(()=>a.w.recover(user,true,current),'stale generation');equal(e.data(),original,'stale write aborted');passed++;
    }
    {
        const authCode=appSource.slice(appSource.indexOf('let authenticating=false;'),appSource.indexOf('function recoveryPrompt('));
        const mk=new Function('OfflineWindow','apiGuard','api','resetSession','loginView','toast','F','tr',authCode+'return {authenticate,sessionExpired};');
        for(const mode of ['ok','wrong','failed','normal']){
            const calls=[],resets=[];let recovered=0;
            const f=mk({isLocked:()=>mode!=='normal',recoveryOwner:async()=>user,
                recover:async(who,paired)=>{equal(who,user,'verified identity');check(paired,'verified pairing');recovered++;}},
                ()=>current,async(path,method,body)=>{calls.push([path,body]);if(mode==='failed')throw Error('401');
                    return {user:path==='/me'&&mode==='wrong'?{id:5,role:'child'}:user,paired:true};},
                (...args)=>resets.push(args),()=>{},()=>{},x=>x,x=>x);
            if(['wrong','failed'].includes(mode)){await rejects(()=>f.authenticate('/pairing/redeem',{code:'x'}),'auth failure');equal(resets,[],'no reset');check(!recovered,'no recovery');}
            else {await f.authenticate('/pairing/redeem',{code:'x'});equal(resets,[mode==='normal'?[]:[true]],'correct reset');check(recovered===(mode==='normal'?0:1),'correct recovery');}
            equal(calls[0][1],mode==='normal'?{code:'x'}:{code:'x',recovery_user_id:4},'identity bound on server');
            if(mode==='ok')check(calls[1][0]==='/me','independent online confirmation');passed++;
        }
    }
    return passed;
}
module.exports=run;
if(require.main===module){
    const fs=require('node:fs'),path=require('node:path');
    const read=p=>fs.readFileSync(path.join(__dirname,'..',p),'utf8');
    run(read('kidontrack/static/offline-window.js'),read('kidontrack/static/extended.js'),read('kidontrack/static/app.js'))
        .then(n=>console.log(n+' revoked profile contract scenarios passed')).catch(e=>{console.error(e);process.exitCode=1;});
}
