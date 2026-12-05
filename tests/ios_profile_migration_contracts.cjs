'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const path=process.argv[2]||require('node:path').join(__dirname,'../mobile/ios/App/NativeProfileMigration.swift');
let code=fs.readFileSync(path,'utf8');if(path.endsWith('.swift'))code=code.split('static let storageScript = #"""\n')[1].split('\n"""#')[0];
const fixture={local:{'kot-offline-generation':'generation-1','kidontrack-language':'fr'},state:{generation:'generation-1',local_revision:7,user:{id:3,role:'child'},paired:true,window:{protocol:1,user_id:3},queue:[{id:'pending-op',grant:'synthetic'}],conflicts:[{id:'conflict-op'}]}};
const raw=JSON.stringify(fixture),api=vm.runInNewContext(code+'\n({validate,snapshot,restore,recoveryProjection})',{TextEncoder});
const copy=v=>JSON.parse(JSON.stringify(v));let count=0;
function reject(change){const f=copy(fixture);change(f);assert.throws(()=>api.validate(JSON.stringify(f)));count++}
assert.deepEqual(JSON.parse(JSON.stringify(api.validate(raw).account)),{id:3,role:'child'});count++;
assert.equal(api.validate('{"local":{},"state":null}').account,null);count++;
reject(f=>f.local['admin-draft']='unexpected');reject(f=>f.state.generation='other');reject(f=>delete f.local['kot-offline-generation']);reject(f=>f.state.window.user_id=4);reject(f=>f.state.paired=false);reject(f=>f.state.user.scoped=true);reject(f=>f.state.user.role='parent');reject(f=>f.state.queue.push(f.state.queue[0]));reject(f=>f.state.local_revision=-1);reject(f=>f.state.conflicts=null);reject(f=>f.state.window.protocol=2);reject(f=>f.local['kot-offline-v2']=JSON.stringify({user:{id:4,role:'child'},queue:[],items:[],agenda:[],material:[]}));
reject(f=>f.state.conflicts.push(f.state.queue[0]));
reject(f=>f.local['kot-offline-v2']=JSON.stringify({user:{id:3,role:'child'},queue:[],items:[],agenda:[],material:[],legacy_conflicts:false}));
assert.throws(()=>api.validate(' '.repeat(8*1024*1024+1)));count++;
// A 401 barrier may have been stored before migration to the signed profile.
const proposed='12345678-1234-4abc-8abc-000000000001',locked=copy(fixture);
locked.local['kot-offline-generation']='revoked:'+proposed+':'+fixture.state.generation;
assert.deepEqual(copy(api.validate(JSON.stringify(locked)).account),{id:3,role:'child'});count++;
const lockedProjected=JSON.parse(api.recoveryProjection(JSON.stringify(locked)));
assert.equal(lockedProjected.state.queue.length,0);count++;
assert.equal(lockedProjected.local['kot-offline-generation'],locked.local['kot-offline-generation']);count++;
lockedProjected.state.generation=proposed;
assert.deepEqual(copy(api.validate(JSON.stringify(lockedProjected)).account),{id:3,role:'child'});count++;
const unsafe=copy(lockedProjected);unsafe.state.queue=[{id:'cannot-replay'}];
assert.throws(()=>api.validate(JSON.stringify(unsafe)));count++;
const unknown=copy(locked);unknown.state.generation='unrelated';
assert.throws(()=>api.validate(JSON.stringify(unknown)));count++;
const malformed=copy(locked);malformed.local['kot-offline-generation']='revoked:invalid';malformed.state.generation='revoked:invalid';
assert.throws(()=>api.validate(JSON.stringify(malformed)));count++;
// Test the exact storage copy logic against an asynchronous IndexedDB double.
function environment(local={},state=null,{present=state!==null,onRead}={}){
    const values=new Map(Object.entries(local));let dbState=copy(state),exists=present,hasRecord=present;
    const later=fn=>queueMicrotask(fn);
    const db={objectStoreNames:{length:1,contains:n=>n==='state'},close(){},createObjectStore(){},transaction(){
        const tx={objectStore(){return {count(){const r={};later(()=>{r.result=hasRecord?1:0;r.onsuccess?.();later(()=>tx.oncomplete?.())});return r},get(){const r={};later(()=>{r.result=hasRecord?copy(dbState):undefined;onRead?.(values);r.onsuccess?.()});return r},add(v){dbState=copy(v);exists=true;hasRecord=true},put(v){dbState=copy(v);exists=true;hasRecord=true}}},abort(){later(()=>tx.onabort?.())}};return tx;
    }};
    const indexedDB={open(){const r={result:db,transaction:{abort(){r.aborted=true}}};later(()=>{if(!exists){r.onupgradeneeded?.();if(r.aborted){r.onerror?.();return}exists=true}r.onsuccess?.()});return r}};
    const localStorage={getItem:k=>values.has(k)?values.get(k):null,setItem:(k,v)=>values.set(k,v)};
    return {api:vm.runInNewContext(code+'\n({validate,snapshot,restore,recoveryProjection})',{TextEncoder,indexedDB,localStorage}),values,state:()=>copy(dbState)};
}
(async()=>{
    const source=environment(fixture.local,fixture.state),target=environment();
    assert.equal(await source.api.snapshot(),raw);count++;
    await target.api.restore(raw);assert.equal(await target.api.snapshot(),raw);count++;
    await target.api.restore(raw);assert.equal(await target.api.snapshot(),raw);count++;
    assert.deepEqual(target.state().queue,fixture.state.queue);assert.deepEqual(source.state(),fixture.state);count+=2;
    const conflict=environment({'kot-offline-generation':'other'});await assert.rejects(conflict.api.restore(raw));assert.equal(conflict.values.get('kot-offline-generation'),'other');count+=2;
    const partial=environment(fixture.local);await partial.api.restore(raw);assert.equal(await partial.api.snapshot(),raw);count++;
    const changed=copy(fixture);changed.state.queue[0].id='other';const different=environment(changed.local,changed.state);await assert.rejects(different.api.restore(raw));assert.equal(different.state().queue[0].id,'other');count+=2;
    const legacy=environment({'kot-offline-v1':'unknown'});await assert.rejects(legacy.api.snapshot());count++;
    const corrupt=environment(fixture.local,null,{present:true});await assert.rejects(corrupt.api.snapshot());count++;
    const concurrent=environment(fixture.local,fixture.state,{onRead:values=>values.set('kot-offline-change','changed-during-read')});await assert.rejects(concurrent.api.snapshot());count++;
    const lateLegacy=environment(fixture.local,fixture.state,{onRead:values=>values.set('kot-offline-v1','unknown')});await assert.rejects(lateLegacy.api.snapshot());count++;
    const both=copy(fixture);
    both.local={'kot-offline-generation':'generation-1','kot-offline-v2':JSON.stringify({user:{id:3,role:'child'},saved:123,items:[{title:'private'}],agenda:[],material:[],queue:[{id:'legacy-pending',title:'Intent'}],legacy_conflicts:[{id:'legacy-conflict'}]}),'kidontrack-language':'fr'};
    both.state.window.tasks=[{title:'private',grant:'old'}];both.state.window.events=[{title:'private'}];
    const bothRaw=JSON.stringify(both),projected=api.recoveryProjection(bothRaw),parsed=JSON.parse(projected);
    assert.deepEqual(parsed.state.queue,[]);count++;
    assert.deepEqual(parsed.state.conflicts,[...both.state.conflicts,...both.state.queue]);count++;
    assert.equal(parsed.state.window.expires_at,'1970-01-01T00:00:00Z');count++;
    assert.deepEqual(parsed.state.window.tasks,[]);assert.deepEqual(parsed.state.window.events,[]);count+=2;
    const old=JSON.parse(parsed.local['kot-offline-v2']);
    assert.equal(old.saved,0);assert.deepEqual(old.queue,[]);assert.deepEqual(old.legacy_conflicts,[{id:'legacy-conflict'},{id:'legacy-pending',title:'Intent'}]);count+=3;
    assert.deepEqual(old.items,[]);count++;
    assert.equal(api.recoveryProjection(projected),projected);count++;
    const recovered=environment();await recovered.api.restore(bothRaw,true);
    assert.equal(await recovered.api.snapshot(),projected);count++;
    await recovered.api.restore(bothRaw,true);assert.equal(await recovered.api.snapshot(),projected);count++;
    const mixed=environment(both.local,both.state);await mixed.api.restore(bothRaw,true);
    assert.equal(await mixed.api.snapshot(),projected);count++;
    const intermediate=environment(parsed.local,both.state);await intermediate.api.restore(bothRaw,true);
    assert.equal(await intermediate.api.snapshot(),projected);count++;
    const changedRecovery=environment(both.local,changed.state);await assert.rejects(changedRecovery.api.restore(bothRaw,true));count++;
    assert.equal(await source.api.snapshot(),raw);count++;
    assert.throws(()=>api.recoveryProjection('{"local":{},"state":null}'));count++;
    // A2: preserve the entire previously valid union, including legacy v2.
    for(const [queued,conflicts] of [[10000,10000],[10000,10001],[20000,20000]]){
        const big=copy(fixture), ops=(prefix,n)=>Array.from({length:n},(_,i)=>({id:prefix+i}));
        big.state.queue=ops('q',queued);big.state.conflicts=ops('c',conflicts);
        big.local={'kot-offline-generation':big.state.generation,'kot-offline-v2':JSON.stringify({user:big.state.user,queue:ops('lq',queued),legacy_conflicts:ops('lc',conflicts),items:[],agenda:[],material:[]}), 'kidontrack-language':'fr'};
        const input=JSON.stringify(big), expected=api.recoveryProjection(input), result=JSON.parse(expected);
        assert.equal(result.state.queue.length,0);count++;
        assert.deepEqual(result.state.conflicts,[...big.state.conflicts,...big.state.queue]);count++;
        const legacyInput=JSON.parse(big.local['kot-offline-v2']), legacyResult=JSON.parse(result.local['kot-offline-v2']);
        assert.deepEqual(legacyResult.legacy_conflicts,[...legacyInput.legacy_conflicts,...legacyInput.queue]);count++;
        assert.equal(legacyResult.queue.length,0);count++;
        assert.equal(api.recoveryProjection(expected),expected);count++;
        const largeTarget=environment();await largeTarget.api.restore(input,true);
        assert.equal(await largeTarget.api.snapshot(),expected);count++;
    }
    reject(f=>{f.state.queue=Array.from({length:20001},(_,i)=>({id:'q'+i}))});
    reject(f=>{f.state.conflicts=Array.from({length:40000},(_,i)=>({id:'c'+i}))});
    console.log('iOS profile migration contracts: '+count+' PASS (IndexedDB double)');
})().catch(e=>{console.error(e);process.exitCode=1});
