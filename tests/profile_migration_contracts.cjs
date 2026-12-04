'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const path=process.argv[2]||require('node:path').join(__dirname,'../mobile/android/app/src/main/assets/profile-migration.js');
const clean=vm.runInNewContext(fs.readFileSync(path,'utf8')+'\ncleanExecutableCache',{URL});
const origin='https://family.home.arpa:8443';
function fixture(scopes=[origin+'/'],keys=['kidontrack-shell-fixture','unrelated']){
    const deleted=[],unregistered=[],sentinel={queue:['operation'],generation:'existing'};
    let regs=scopes.map(scope=>({scope,unregister:async()=>{unregistered.push(scope);regs=regs.filter(x=>x.scope!==scope);return true}}));
    const sw={controller:true,getRegistrations:async()=>regs};
    const caches={keys:async()=>keys,delete:async key=>{deleted.push(key);keys=keys.filter(x=>x!==key);return true}};
    return {sw,caches,deleted,unregistered,sentinel};
}
(async()=>{
    const x=fixture();assert.equal(await clean(false,x.sw,x.caches,origin),true);
    assert.deepEqual(x.deleted,['kidontrack-shell-fixture']);assert.deepEqual(x.unregistered,[origin+'/']);
    assert.deepEqual(x.sentinel,{queue:['operation'],generation:'existing'});
    assert.equal(await clean(true,x.sw,x.caches,origin),false);x.sw.controller=null;
    assert.equal(await clean(true,x.sw,x.caches,origin),true);
    for(const f of [fixture(['https://other.invalid/']),fixture(Array(33).fill(origin+'/')),fixture([],Array(65).fill('other'))]){
        assert.equal(await clean(false,f.sw,f.caches,origin),false);assert.equal(f.deleted.length,0);assert.equal(f.unregistered.length,0);
    }
    const failure=fixture();failure.caches.delete=async()=>false;
    assert.equal(await clean(false,failure.sw,failure.caches,origin),false);
    const pending=fixture();assert.equal(await clean(true,pending.sw,pending.caches,origin),false);assert.equal(pending.deleted.length,0);
    console.log('Android cache-only profile migration contracts PASS');
})().catch(error=>{console.error(error);process.exitCode=1});
