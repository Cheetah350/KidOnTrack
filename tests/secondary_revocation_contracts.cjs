'use strict';
async function run(callback,offline,worker,app){
    let passed=0;
    const check=(v,m)=>{if(!v)throw Error(m||'assert')};
    const eq=(a,b,m)=>check(JSON.stringify(a)===JSON.stringify(b),m||'mismatch');
    const callbackRunner=new Function('location','history','document','localStorage','navigator','window','KotNativeTransport','OfflineWindow','fetch','sessionStorage','URLSearchParams',callback.replace('(async()=>{','return (async()=>{'));
    for(const mode of ['finish401','finishStale','handoff401','finish200','handoff200','unavailable','missingGeneration']){
        const handoff=mode.startsWith('handoff'),state=handoff?'n_'+'a'.repeat(43):'b'.repeat(43);
        const box={},link={},calls=[],locks=[],replacements=[];
        let generation=mode==='missingGeneration'?null:'original';
        const params=class{get(k){return k==='state'?state:'code'}};
        await callbackRunner({search:'?fixture',replace:p=>replacements.push(p)},{replaceState(){}},
            {documentElement:{},querySelector:s=>s==='#oauth-status'?box:link},
            {getItem:()=> 'en'},{language:'en'},{isSecureContext:true},{ready:async()=>true},
            {captureGeneration:()=>generation,lockSession:async expected=>{locks.push(expected);return expected===generation;}},
            async p=>{calls.push(p);if(p.startsWith('/static/'))return {ok:false};
                if(mode==='unavailable')throw Error('offline');if(mode==='finishStale')generation='new';
                const status=mode.endsWith('200')?200:401;return {ok:status===200,status};},
            {setItem(){}},params);
        eq(locks,['finish401','finishStale'].includes(mode)?['original']:[],'wrong lock origin');
        eq(replacements,mode==='finish200'?['/#extended']:[],'wrong navigation');
        if(mode==='missingGeneration')check(calls.length===1,'no request when generation unavailable');
        if(mode==='handoff200')check(link.hidden===true,'native handoff notice');passed++;
    }
    const fragment=worker.slice(worker.indexOf('function workerRevocationBinding('),worker.indexOf("self.addEventListener('notificationclick'"));
    const code=fragment+'\nreturn {workerRevocationBinding,workerRevocationState};';
    const original={generation:'old',local_revision:7,user:{id:4,role:'child'},paired:true,
        window:{protocol:1,user_id:4,expires_at:'2027-01-01T00:00:00Z'},queue:[{id:'one'}],conflicts:[]};
    const clone=x=>JSON.parse(JSON.stringify(x)),later=fn=>Promise.resolve().then(fn);
    function fixture(raw=original){
        let data=clone(raw),beforeWrite=null;
        const db={close(){},transaction(_,mode){
            let next=null,aborted=false;
            const tx={objectStore(){return {get(){
                const req={};later(()=>{if(mode==='readwrite')beforeWrite?.();if(aborted)return;req.result=clone(data);req.onsuccess();
                    later(()=>{if(aborted)return;if(next)data=clone(next);tx.oncomplete();});});return req;
            },put(v){next=v;}}},abort(){aborted=true;later(()=>tx.onabort?.());}};
            return tx;
        }};
        const idb={open(){const req={result:db};later(()=>req.onsuccess());return req;}};
        const crypto={randomUUID:()=> '12345678-1234-4abc-8abc-000000000001'};
        const api=new Function('self','indexedDB','crypto','setTimeout','clearTimeout',code)({indexedDB:idb},idb,crypto,()=>1,()=>{});
        return {api,data:()=>clone(data),change:v=>data=clone(v),before:fn=>beforeWrite=fn};
    }
    {
        const f=fixture(),b=await f.api.workerRevocationState();
        eq(b,{generation:'old',id:4,role:'child'});eq(await f.api.workerRevocationState(b),b);
        eq(f.data().queue,original.queue);eq(f.data().conflicts,original.conflicts);
        check(f.data().revocation_marker==='revoked:12345678-1234-4abc-8abc-000000000001:old','durable marker');
        eq(await f.api.workerRevocationState(),null,'already locked');passed++;
    }
    for(const change of [{generation:'new'},{user:{id:5,role:'child'}},{user:{id:4,role:'parent'}},{revocation_marker:'existing'}]){
        const f=fixture(),b=await f.api.workerRevocationState(),changed={...original,...change};
        f.before(()=>f.change(changed));eq(await f.api.workerRevocationState(b),null,'stale worker');
        eq(f.data(),changed,'never overwrite new account');passed++;
    }
    for(const bad of [{generation:'revoked:invalid'},{user:{id:4,role:'parent',scoped:true}},{window:{protocol:1,user_id:4,expires_at:'1970-01-01T00:00:00Z'}}]){
        const f=fixture({...original,...bad});eq(await f.api.workerRevocationState(),null,'invalid binding');passed++;
    }
    const handler=app.slice(app.indexOf('async function workerSessionCheck('),app.indexOf("if(!window.__kotNativeVerifiedShell&&'serviceWorker'in navigator)",app.indexOf('async function workerSessionCheck(')));
    for(const mode of ['bound','stale','other','unbound','mismatch','offline']){
        let locks=0,probes=0;const user={id:4,role:'child'};
        const f=new Function('me','apiGeneration','apiGuard','api','sessionExpired',handler+'\nreturn workerSessionCheck;')(
            user,()=> 'old',()=>()=>{},async()=>{probes++;if(mode==='offline')throw Error('offline');return {user:mode==='mismatch'?{id:5,role:'child'}:user};},async()=>{locks++;});
        await f({kind:'kot-session-check',binding:mode==='bound'?{generation:'old',id:4,role:'child'}:mode==='stale'?{generation:'new',id:4,role:'child'}:mode==='other'?{generation:'old',id:5,role:'child'}:null});
        eq(locks,['bound','mismatch'].includes(mode)?1:0,'wrong renderer lock');eq(probes,mode==='bound'?0:1);passed++;
    }
    const storageCode=offline.slice(0,offline.indexOf('    function civilDay('))+'return {lockSession,captureGeneration:marker,projectRevoked,recoveryInfo};})();';
    const values=new Map([['kot-offline-generation','new']]);
    const api=new Function('localStorage','window',storageCode+'return OfflineWindow;')(
        {getItem:k=>values.get(k),setItem:(k,v)=>values.set(k,v)}, {});
    eq(await api.lockSession('old'),false);eq(values.get('kot-offline-generation'),'new');passed++;
    const info=api.recoveryInfo('revoked:12345678-1234-4abc-8abc-000000000002:old');
    const other='revoked:12345678-1234-4abc-8abc-000000000001:old';
    const projected=api.projectRevoked({...original,revocation_marker:other},info);
    eq(projected.next.queue,[]);eq(projected.next.conflicts,original.queue);passed++;
    eq(api.projectRevoked({generation:'old',revocation_marker:other},info),{owner:null,next:null});passed++;
    let rejected=false;try{api.projectRevoked({...original,revocation_marker:other.replace(':old',':different')},info)}catch{rejected=true}
    check(rejected,'unrelated durable marker refused');passed++;
    return passed;
}
module.exports=run;
if(require.main===module){
    const fs=require('node:fs'),path=require('node:path');
    const read=p=>fs.readFileSync(path.join(__dirname,'..','kidontrack/static',p),'utf8');
    run(read('calendar-oauth.js'),read('offline-window.js'),read('sw.js'),read('app.js'))
        .then(n=>console.log(n+' secondary revocation contracts passed')).catch(e=>{console.error(e);process.exitCode=1;});
}
