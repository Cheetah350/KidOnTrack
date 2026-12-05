const assert=require('node:assert/strict'),fs=require('node:fs');
const source=process.argv[2]?fs.readFileSync(process.argv[2],'utf8'):fs.readFileSync(require('node:path').join(__dirname,'../kidontrack/static/app.js'),'utf8');
const start=source.indexOf('function apiGeneration()'),end=source.indexOf('\n',source.indexOf('current();return value;',start));
assert(start>=0&&end>start);
const fragment=source.slice(start,source.indexOf('\n}',end)+2);
const factory=new Function(`let me={role:'child',id:1},apiSessionEpoch=0,generation='a',resets=0,logins=0,unavailable=0,calls=0,queue=['pending'],handler=()=>Promise.resolve(response(200)),preflight=()=>Promise.resolve();
const tr=x=>x,localStorage={getItem:()=>generation},OfflineParent={cached:()=>undefined},OfflineWindow={isLocked:()=>false},AdminConnection={requireOnline:()=>preflight(),unavailable:()=>unavailable++};
function response(status,value={ok:true}){return {status,ok:status===200,json:async()=>value};}
function fetch(){calls++;return handler();}function resetSession(){apiSessionEpoch++;me=null;queue=[];resets++;}function loginView(){logins++;}async function sessionExpired(){apiSessionEpoch++;me=null;resets++;loginView();}
${fragment}
return {api,response,switchAccount(){apiSessionEpoch++;me={role:'child',id:2};generation='b';},parent(){me={role:'parent',id:1};},crossTab(){generation='c';},epoch(){apiSessionEpoch++;},handle(f){handler=f},preflight(f){preflight=f},stats(){return {resets,logins,unavailable,calls,queue}}};`);
const deferred=()=>{let resolve,reject;const promise=new Promise((a,b)=>{resolve=a;reject=b});return {promise,resolve,reject};};
const stale=e=>e.stale===true&&!e.network&&e.status===undefined;
(async()=>{
 for(const status of [200,401,503]){const x=factory(),d=deferred();x.handle(()=>d.promise);const p=x.api('/me');x.switchAccount();d.resolve(x.response(status));await assert.rejects(p,stale);assert.deepEqual(x.stats(),{resets:0,logins:0,unavailable:0,calls:1,queue:['pending']});}
 for(const status of [200,503]){const x=factory(),d=deferred(),started=deferred();x.handle(async()=>({status,ok:status===200,json:()=>{started.resolve();return d.promise;}}));const p=x.api('/me');await started.promise;x.switchAccount();d.resolve({ok:true});await assert.rejects(p,stale);assert.equal(x.stats().resets,0);assert.equal(x.stats().unavailable,0);}
 {const x=factory(),d=deferred();x.handle(()=>d.promise);const p=x.api('/me');x.switchAccount();d.reject(Error('offline'));await assert.rejects(p,stale);assert.equal(x.stats().unavailable,0);}
 {const x=factory(),d=deferred();x.parent();x.preflight(()=>d.promise);const p=x.api('/tasks','POST',{});x.switchAccount();d.resolve();await assert.rejects(p,stale);assert.equal(x.stats().calls,0);}
 {const x=factory(),d=deferred();x.handle(()=>d.promise);const p=x.api('/me');x.crossTab();d.resolve(x.response(401));await assert.rejects(p,stale);assert.equal(x.stats().resets,0);}
 {const x=factory(),d=deferred();x.handle(()=>d.promise);const p=x.api('/me');x.epoch();d.resolve(x.response(401));await assert.rejects(p,stale);assert.equal(x.stats().resets,0);}
 {const x=factory();x.handle(async()=>x.response(401));await assert.rejects(x.api('/me'),e=>e.status===401&&!e.stale);assert.equal(x.stats().resets,1);assert.equal(x.stats().logins,1);assert.deepEqual(x.stats().queue,['pending']);}
 {const x=factory();x.handle(async()=>x.response(401));await assert.rejects(x.api('/login','POST',{}),e=>e.status===401&&!e.stale);assert.equal(x.stats().resets,0);}
 {const x=factory();x.handle(async()=>x.response(503));await assert.rejects(x.api('/me'),e=>e.status===503&&e.network);assert.equal(x.stats().unavailable,1);}
 {const x=factory();assert.deepEqual(await x.api('/me'),{ok:true});}
 {const x=factory();let read=false;x.handle(async()=>({status:401,ok:false,json:()=>{read=true;throw Error('body');}}));await assert.rejects(x.api('/me'),e=>e.status===401);assert.equal(read,false);assert.deepEqual(x.stats().queue,['pending']);assert.equal(x.stats().resets,1);}
 console.log('14 API session guard scenarios passed');
})().catch(e=>{console.error(e);process.exitCode=1;});
