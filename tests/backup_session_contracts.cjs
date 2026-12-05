'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs');
const source=fs.readFileSync(process.argv[2]||require('node:path').join(__dirname,'../kidontrack/static/app.js'),'utf8');
const start=source.indexOf('function apiGeneration()'),end=source.indexOf('\n}',source.indexOf('async function downloadBackup()'))+2;
assert(start>=0&&end>start);
const fragment=source.slice(start,end);
const factory=new Function("assert",`let me={id:1,role:'parent'},apiSessionEpoch=0,generation='g',today='2026-12-05',calls=[],downloads=[],notices=[],revoked=[],preflight=async()=>{},handler=async()=>response();
const tr=x=>x,localStorage={getItem:()=>generation},AdminConnection={requireOnline:()=>preflight()},toast=x=>notices.push(x);async function sessionExpired(){apiSessionEpoch++;me=null;generation='revoked'}
const URL={createObjectURL:blob=>{assert.equal(blob,'synthetic');return 'blob:fixture'},revokeObjectURL:url=>revoked.push(url)};
const document={createElement:tag=>({click(){assert.equal(tag,'a');downloads.push([this.href,this.download]);}})};
const setTimeout=fn=>fn();
function response(status=200,type='application/octet-stream',redirected=false,blob=async()=>'synthetic'){return {ok:status===200,status,redirected,headers:{get:()=>type},blob};}
function fetch(path,options){calls.push([path,options]);return handler();}
${fragment}
return {downloadBackup,response,handle:f=>handler=f,preflight:f=>preflight=f,switchAccount(){me={id:2,role:'parent'};apiSessionEpoch++;generation='other'},crossTab(){generation='other'},child(){me={id:2,role:'child'}},scoped(){me={id:1,role:'parent',scoped:true}},stats(){return {calls,downloads,notices,revoked}}};`);
const deferred=()=>{let resolve,reject;const promise=new Promise((a,b)=>{resolve=a;reject=b});return {promise,resolve,reject};};
const stale=e=>e.stale===true;
(async()=>{
    {const x=factory(assert);await x.downloadBackup();assert.deepEqual(x.stats().calls,[['/api/backup',{method:'POST',headers:{'X-KidOnTrack':'1'},cache:'no-store',redirect:'error'}]]);assert.deepEqual(x.stats().downloads,[['blob:fixture','KidOnTrack-2026-12-05.sqlite3']]);assert.equal(x.stats().notices.length,1);assert.deepEqual(x.stats().revoked,['blob:fixture']);}
    for(const mode of ['child','scoped']){const x=factory(assert);x[mode]();await assert.rejects(x.downloadBackup());assert.equal(x.stats().calls.length,0);}
    {const x=factory(assert),d=deferred();x.preflight(()=>d.promise);const p=x.downloadBackup();x.switchAccount();d.resolve();await assert.rejects(p,stale);assert.equal(x.stats().calls.length,0);}
    {const x=factory(assert);x.preflight(async()=>{throw Error('offline')});await assert.rejects(x.downloadBackup());assert.equal(x.stats().calls.length,0);}
    for(const change of ['switchAccount','crossTab']){const x=factory(assert),d=deferred(),started=deferred();x.handle(()=>{started.resolve();return d.promise});const p=x.downloadBackup();await started.promise;x[change]();d.resolve(x.response());await assert.rejects(p,stale);assert.equal(x.stats().downloads.length,0);assert.equal(x.stats().notices.length,0);}
    {const x=factory(assert),d=deferred(),started=deferred();x.handle(async()=>x.response(200,'application/octet-stream',false,()=>{started.resolve();return d.promise}));const p=x.downloadBackup();await started.promise;x.switchAccount();d.resolve('synthetic');await assert.rejects(p,stale);assert.equal(x.stats().downloads.length,0);}
    {const x=factory(assert),d=deferred(),started=deferred();x.handle(()=>{started.resolve();return d.promise});const p=x.downloadBackup();await started.promise;x.switchAccount();d.reject(Error('offline'));await assert.rejects(p,stale);assert.equal(x.stats().downloads.length,0);}
    for(const args of [[401],[200,'text/html'],[200,'application/octet-stream',true]]){const x=factory(assert);x.handle(async()=>x.response(...args));await assert.rejects(x.downloadBackup());assert.equal(x.stats().downloads.length,0);}
    console.log('12 guarded backup scenarios PASS');
})().catch(error=>{console.error(error);process.exitCode=1});
