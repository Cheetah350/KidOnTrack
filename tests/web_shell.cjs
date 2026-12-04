'use strict';
// Run with node tests/web_shell.cjs in an isolated checkout; no network.
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const {webcrypto,createHash}=require('node:crypto');
const worker=fs.readFileSync(require('node:path').join(__dirname,'../kidontrack/static/sw.js'),'utf8');
const origin='https://fixture.invalid';
const hash=v=>createHash('sha256').update(v).digest('hex');
const cacheMap=new Map();
const key=v=>typeof v==='string'?new URL(v,origin).href:v.url;
class Cache {
  constructor(){this.entries=new Map()}
  // CacheStorage stores an independent byte snapshot; match never returns a
  // tee of a Response retained by a previous request.
  async match(v){
    const stored=this.entries.get(key(v));
    return stored&&new Response(stored.body,{status:stored.status,statusText:stored.statusText,headers:stored.headers});
  }
  async put(v,response){
    const body=response.body===null?null:await response.arrayBuffer();
    this.entries.set(key(v),{body,status:response.status,statusText:response.statusText,headers:[...response.headers]});
  }
  async delete(v){return this.entries.delete(key(v))}
}
const caches={
  async open(n){if(!cacheMap.has(n))cacheMap.set(n,new Cache());return cacheMap.get(n)},
  async keys(){return [...cacheMap.keys()]},
  async delete(n){return cacheMap.delete(n)}
};
function bundle(label){
  const files={'/':label+' home',['/static/app.js?v='+label]:label+' script'};
  const content={assets:Object.entries(files).map(([url,value])=>({bytes:Buffer.byteLength(value),sha256:hash(value),url})),
                 protocol:1,worker_sha256:hash(worker)};
  return {files,manifest:{...content,bundle_id:hash(JSON.stringify(content))}};
}
function runtime(b,corrupt=false,offline=false,windows=[]){
  const events={};
  const self={location:{origin},clients:{async claim(){},async matchAll(){return windows}},addEventListener(n,f){events[n]=f}};
  const fetch=async path=>{
    if(offline)throw Error('Network unavailable');
    const u=new URL(typeof path==='string'?path:path.url,origin);
    if(u.pathname==='/web-bundle.json')return new Response(JSON.stringify(b.manifest));
    const value=b.files[u.pathname+u.search];
    return value===undefined?new Response('missing',{status:404}):new Response(corrupt&&u.pathname!=='/'?'corrupted':value);
  };
  vm.runInNewContext('const BUNDLE_ID='+JSON.stringify(b.manifest.bundle_id)+';\n'+worker,{self,caches,fetch,URL,Response,Request,TextEncoder,TextDecoder,crypto:webcrypto,Uint8Array});
  return {
    fire(n){let p;events[n]({waitUntil(v){p=v}});return p},
    request(path,{navigate=false,clientId='',resultingClientId='new-window'}={}){
      let p;
      const request=new Request(new URL(path,origin));
      if(navigate)Object.defineProperty(request,'mode',{value:'navigate'});
      events.fetch({request,clientId,resultingClientId,respondWith(v){p=v}});return p;
    }
  };
}
(async()=>{
  const a=bundle('a'),b=bundle('b'),c=bundle('c'),d=bundle('d'),waiting=bundle('waiting');
  const name=x=>'kidontrack-shell-'+x.manifest.bundle_id;
  const first=runtime(a);await first.fire('install');await first.fire('activate');
  assert.equal(await (await first.request('/')).text(),'a home');
  // The byte digest does not cover HTTP headers. Even a verified body
  // with corrupted metadata must retain the mandatory document policy.
  const stored=await caches.open(name(a));
  const installed=await stored.match('/');
  assert.equal(installed.headers.get('content-type'),'text/html; charset=utf-8');
  assert.ok(installed.headers.get('content-security-policy').includes("frame-ancestors 'none'"));
  assert.equal(await installed.text(),'a home');
  await stored.put('/',new Response('a home',{headers:{'Content-Type':'text/plain','Refresh':'0;url=https://bad.invalid'}}));
  const recovered=await runtime(a,false,true).request('/',{navigate:true});
  assert.equal(await recovered.text(),'a home');
  assert.equal(recovered.headers.get('content-type'),'text/html; charset=utf-8');
  assert.ok(recovered.headers.get('content-security-policy').includes("frame-ancestors 'none'"));
  assert.equal(recovered.headers.get('refresh'),null);
  assert.equal(recovered.headers.get('x-content-type-options'),'nosniff');
  // Exact verified bytes are sufficient even if the server is unreachable.
  await runtime(a,false,true).fire('install');
  assert.equal(await (await runtime(a,false,true).request('/')).text(),'a home');
  const malformed=runtime({...a,manifest:{...a.manifest,unexpected:true}});
  await caches.delete(name(a));
  await assert.rejects(malformed.fire('install'));
  await first.fire('install');await first.fire('activate');
  const invalid=runtime(b,true);await assert.rejects(invalid.fire('install'));
  assert.ok(!cacheMap.has(name(b)));assert.ok(cacheMap.has(name(a)));
  const next=runtime(c);await next.fire('install');
  await runtime(waiting).fire('install'); // not activated; must not be used as fallback
  await (await caches.open(name(c))).delete('/static/app.js?v=c');
  await next.fire('activate');
  assert.equal(await (await next.request('/')).text(),'a home');
  assert.equal(await (await next.request('/static/app.js?v=a')).text(),'a script');
  assert.equal(await (await runtime(c).request('/')).text(),'a home');
  const final=runtime(d);await final.fire('install');await final.fire('activate');
  assert.equal(await (await final.request('/')).text(),'d home');
  assert.ok(cacheMap.has(name(a)));assert.ok(!cacheMap.has(name(c)));
  // Runtime recovery never substitutes a newer bundle's asset or manifest.
  const active=await caches.open(name(d));
  await active.put('/static/app.js?v=d',new Response('tampered'));
  assert.equal((await runtime(d,false,true).request('/static/app.js?v=d')).status,503);
  assert.equal((await runtime(d,true).request('/static/app.js?v=d')).status,503);
  assert.equal(await (await final.request('/static/app.js?v=d')).text(),'d script');
  assert.equal(await (await runtime(d,false,true).request('/static/app.js?v=d')).text(),'d script');
  assert.equal((await final.request('/static/app.js?v=a')).status,503);
  // StaticFiles can resolve encoded/duplicated path aliases to a signed
  // file; never let those requests escape the selected shell policy.
  const aliasRuntime=runtime({...d,files:{...d.files,
    '/static/index.html':'unverified home',
    '/static/vendor/tesseract/worker.min.js':'optional online OCR'}});
  for(const path of ['/static/%61pp.js?v=d','/%73tatic/app.js?v=d','/static%2Fapp.js?v=d',
      '/static//app.js?v=d','/static/a%2F..%2Fapp.js?v=d','/static/%5Capp.js?v=d',
      '/static/index.html','/static/index.html?v=d','/static/app.js?v=%64']){
    const response=await aliasRuntime.request(path);
    assert.equal(response?.status,503,'unverified alias '+path);
  }
  assert.equal(await (await aliasRuntime.request('/static/vendor/tesseract/worker.min.js')).text(),'optional online OCR');
  assert.equal(aliasRuntime.request('/api/me'),undefined);
  await active.put('/web-bundle.json',new Response('{bad json'));
  assert.equal((await runtime(d,false,true).request('/')).status,503);
  assert.equal(await (await final.request('/')).text(),'d home');
  // New server data cannot repair an older selected bundle's manifest.
  await active.delete('/web-bundle.json');
  const newer=runtime({...d,manifest:{...a.manifest,bundle_id:d.manifest.bundle_id}});
  assert.equal((await newer.request('/')).status,503);
  assert.equal(await (await final.request('/')).text(),'d home');
  // Reinstall a previously activated verified fallback: retain it on
  // a corrupted resource response rather than overwrite/delete it.
  const rollback=runtime(a,true);
  await rollback.fire('install');await rollback.fire('activate');
  assert.equal(await (await rollback.request('/')).text(),'a home');
  assert.equal(await (await rollback.request('/static/app.js?v=a')).text(),'a script');
  assert.ok(cacheMap.has(name(d)));
  const old=await caches.open(name(a));
  await old.delete('/static/app.js?v=a');
  await assert.rejects(runtime(a,true).fire('install'));
  assert.ok(cacheMap.has(name(a))&&cacheMap.has(name(d)));
  assert.equal(await (await runtime(a).request('/static/app.js?v=a')).text(),'a script');
  await old.delete('/static/app.js?v=a');
  assert.equal((await runtime(a,false,true).request('/static/app.js?v=a')).status,503);
  // Cold-start recovery must not turn a missing marker into a sticky null.
  const cold={navigate:true};
  cacheMap.clear();
  const e=bundle('e'),f=bundle('f');
  const initial=runtime(e);await initial.fire('install');await initial.fire('activate');
  const eCache=await caches.open(name(e));await eCache.delete('/__kot-shell-selection');
  const withoutMarker=runtime(e,false,true);
  assert.equal((await withoutMarker.request('/static/app.js?v=e')).status,503);
  assert.equal((await withoutMarker.request('/',{...cold,clientId:'old'})).status,503);
  assert.equal((await runtime(e,false,true,[{id:'old'}]).request('/',cold)).status,503);
  assert.equal(await (await withoutMarker.request('/',cold)).text(),'e home');
  assert.equal(await (await runtime(e,false,true).request('/static/app.js?v=e')).text(),'e script');
  // A valid selection and intact HTML do not make a partial generation bootable.
  const partialCold=await caches.open(name(e));
  await partialCold.delete('/static/app.js?v=e');
  assert.equal((await runtime(e,false,true).request('/',cold)).status,503);
  assert.equal(await (await runtime(e,false,true).request('/',{navigate:true,clientId:'old'})).text(),'e home');
  assert.equal((await runtime(e,true).request('/',cold)).status,503);
  assert.equal(await (await partialCold.match('/__kot-shell-selection')).text(),name(e));
  assert.equal(await (await runtime(e).request('/',cold)).text(),'e home');
  assert.equal(await (await runtime(e,false,true).request('/static/app.js?v=e')).text(),'e script');
  // Total shell-cache eviction cannot be repaired without network bytes.
  // The same worker can retry after a transient failure; no queue is cleared.
  cacheMap.clear();
  assert.equal((await runtime(e,false,true).request('/',cold)).status,503);
  assert.equal(cacheMap.size,0);
  const recovery=runtime(e);
  assert.equal((await recovery.request('/')).status,503);
  assert.equal(await (await recovery.request('/',cold)).text(),'e home');
  assert.equal(await (await runtime(e,false,true).request('/static/app.js?v=e')).text(),'e script');
  // An unrelated waiting cache is not a fallback. Reject a newer manifest
  // and a partial download, retaining any existing cache until exact repair.
  cacheMap.clear();await runtime(f).fire('install');
  const wrongServer=runtime({...f,manifest:{...f.manifest,bundle_id:e.manifest.bundle_id}});
  assert.equal((await wrongServer.request('/',cold)).status,503);
  assert.ok(cacheMap.has(name(f)));assert.ok(!cacheMap.has(name(e)));
  assert.equal((await runtime(e,true).request('/',cold)).status,503);
  assert.ok(!cacheMap.has(name(e)));
  await runtime(e).fire('install');
  const partial=await caches.open(name(e));await partial.delete('/static/app.js?v=e');
  assert.equal((await runtime(e,true).request('/',cold)).status,503);
  assert.ok(cacheMap.has(name(e))&&cacheMap.has(name(f)));
  assert.equal(await (await runtime(e).request('/',cold)).text(),'e home');
  // An oversized or partial marker is never a valid selection. Repair an
  // intact exact cache on a fresh navigation, not on a subresource request.
  cacheMap.clear();await runtime(e).fire('install');await runtime(e).fire('activate');
  const corruptMarker=await caches.open(name(e));
  await corruptMarker.put('/__kot-shell-selection',new Response('x'.repeat(200000)));
  const markerRecovery=runtime(e,false,true);
  assert.equal((await markerRecovery.request('/static/app.js?v=e')).status,503);
  assert.equal(await (await markerRecovery.request('/',cold)).text(),'e home');
  // A surviving rollback pointer is authoritative. Do not select f just
  // because the prior shell was evicted and the server now serves f.
  await (await caches.open(name(f))).put('/__kot-shell-selection',new Response(name(e)));
  await caches.delete(name(e));
  assert.equal((await runtime(f).request('/',cold)).status,503);
  assert.equal(await (await (await caches.open(name(f))).match('/__kot-shell-selection')).text(),name(e));
  console.log('Shell install, integrity, activation rollback, persistent selection, runtime repair, safe reinstall, no mixing and cold-start selection recovery: PASS');
})().catch(error=>{console.error(error);process.exitCode=1});
