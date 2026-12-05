'use strict';
// BUNDLE_ID is injected by the server from the immutable, hashed shell inventory.
// The new worker waits until old windows close. Never force a reload of a form.
const CACHE='kidontrack-shell-'+BUNDLE_ID;
const MANIFEST='/web-bundle.json';
const SELECTION='/__kot-shell-selection';
const PREFIX='kidontrack-shell-';
let selectedShell=null, recoveringShell=null;
const hex=bytes=>Array.from(new Uint8Array(bytes),b=>b.toString(16).padStart(2,'0')).join('');
function safeAsset(url){
    if(typeof url!=='string'||url.length>1024||!/^\/[\x21-\x7e]*$/.test(url)||url.startsWith('//'))return false;
    const u=new URL(url,self.location.origin);
    return u.origin===self.location.origin&&!u.hash&&u.pathname+u.search===url
        &&!/[\\%]/.test(u.pathname)&&(u.pathname==='/'||u.pathname==='/manifest.webmanifest'||u.pathname.startsWith('/static/'));
}
// Manifest grammar matches the offline signer and native package format.
// Keep this separate from request routing: wrong-version requests still need
// interception so a known path cannot fall back to unverified server bytes.
function inventoryPath(url){
    if(typeof url!=='string'||url.length>1024||!/^\/[A-Za-z0-9_./?=&-]*$/.test(url)||url.startsWith('//')||/[\r\n]/.test(url))return null;
    const parts=url.split('?'),path=parts[0];
    if(parts.length>2||(parts.length===2&&!parts[1]))return null;
    if(path==='/'||path==='/manifest.webmanifest')return parts.length===1?(path==='/'?'index.html':'manifest.webmanifest'):null;
    if(!path.startsWith('/static/'))return null;
    const relative=path.slice(8);
    return relative.split('/').some(part=>!part||part==='.'||part==='..')?null:relative;
}
const isDigest=value=>typeof value==='string'&&value.length===64&&/^[a-f0-9]{64}$/.test(value);
async function validateManifest(manifest,expected){
    if(!manifest||typeof manifest!=='object'||Array.isArray(manifest)||Object.keys(manifest).length!==4
       ||manifest.protocol!==1||manifest.bundle_id!==expected||!isDigest(expected)
       ||!Array.isArray(manifest.assets)||manifest.assets.length>256||!manifest.assets.length
       ||!isDigest(manifest.worker_sha256))throw Error('Shell manifest mismatch');
    const seen=new Set(),paths=new Set();
    let total=0;
    for(const entry of manifest.assets){
        const path=inventoryPath(entry?.url);
        if(!entry||typeof entry!=='object'||Array.isArray(entry)||Object.keys(entry).length!==3
           ||path===null||paths.has(path)||seen.has(entry.url)||!Number.isSafeInteger(entry.bytes)||entry.bytes<0||entry.bytes>8*1024*1024||!isDigest(entry.sha256))
            throw Error('Invalid shell inventory');
        total+=entry.bytes;seen.add(entry.url);paths.add(path);
    }
    if(!seen.has('/')||total>8*1024*1024)throw Error('Invalid shell size');
    // Match the server's canonical, lexicographically sorted JSON representation.
    const canonical=JSON.stringify({assets:manifest.assets.map(e=>({bytes:e.bytes,sha256:e.sha256,url:e.url})),
        protocol:manifest.protocol,worker_sha256:manifest.worker_sha256});
    if(hex(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(canonical)))!==expected)
        throw Error('Shell manifest identity mismatch');
}
const MAX_SHELL_BYTES=8*1024*1024,MAX_MANIFEST_BYTES=512*1024;
async function boundedBody(response,limit){
    if(!Number.isSafeInteger(limit)||limit<0||limit>MAX_SHELL_BYTES)throw Error('Invalid shell size');
    const bytes=new Uint8Array(limit);
    if(!response.body)return bytes.subarray(0,0);
    const reader=response.body.getReader();
    let offset=0,finished=false;
    try{
        for(;;){
            const {done,value}=await reader.read();
            if(done){finished=true;return bytes.subarray(0,offset);}
            if(!(value instanceof Uint8Array)||value.byteLength>limit-offset)throw Error('Shell response exceeds size');
            bytes.set(value,offset);offset+=value.byteLength;
        }
    }finally{
        // A cloned Response is a tee; awaiting cancellation could block until
        // the original branch is consumed. Never wait for that branch here.
        if(!finished)void reader.cancel().catch(()=>{});
        reader.releaseLock();
    }
}
async function readManifest(response){
    if(response?.status!==200||response.redirected)throw Error('Shell manifest unavailable');
    return JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(await boundedBody(response,MAX_MANIFEST_BYTES)));
}
async function checkResponse(response,entry,retain=false){
    try{
        if(response?.status!==200||response.redirected)throw Error('Shell resource unavailable');
        // A cache audit only needs the bytes once. Avoid an unread tee branch.
        const bytes=await boundedBody(retain?response.clone():response,entry.bytes);
        if(bytes.byteLength!==entry.bytes||hex(await crypto.subtle.digest('SHA-256',bytes))!==entry.sha256)
            throw Error('Shell integrity check failed');
        return bytes;
    }catch(error){
        // Cancel the other tee branch as well on invalid input. Do not await
        // cancellation: CacheStorage/fetch implementations may defer it.
        if(response?.body&&!response.body.locked)void response.body.cancel().catch(()=>{});
        throw error;
    }
}
// Hashes authenticate bytes, not cached HTTP metadata. Serve verified public
// shell assets with a fixed policy and MIME type, not attacker-controlled
// Refresh, Location, Content-Type or missing CSP from CacheStorage.
const SHELL_CSP="default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; worker-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'";
async function verifiedAssetResponse(response,entry){
    const bytes=await checkResponse(response,entry);
    const path=entry.url.split('?')[0];
    const types={js:'text/javascript; charset=utf-8',css:'text/css; charset=utf-8',json:'application/json',svg:'image/svg+xml',png:'image/png',html:'text/html; charset=utf-8',txt:'text/plain; charset=utf-8'};
    const extension=path.split('.').pop();
    const mime=path==='/'?'text/html; charset=utf-8':path==='/manifest.webmanifest'?'application/manifest+json':
        Object.prototype.hasOwnProperty.call(types,extension)?types[extension]:'application/octet-stream';
    return new Response(bytes,{headers:{'Content-Type':mime,'Cache-Control':'no-store',
        'Content-Security-Policy':SHELL_CSP,'X-Content-Type-Options':'nosniff','X-Frame-Options':'DENY','Referrer-Policy':'no-referrer'}});
}
async function readMarker(response){
    if(response?.status!==200||response.redirected)return null;
    try{
        const raw=await boundedBody(response,PREFIX.length+64);
        const value=new TextDecoder('utf-8',{fatal:true}).decode(raw);
        return raw.byteLength===PREFIX.length+64&&/^kidontrack-shell-[a-f0-9]{64}$/.test(value)?value:null;
    }catch{return null;}
}
async function verifiedCache(name){
    if(!/^kidontrack-shell-[a-f0-9]{64}$/.test(name)||!(await caches.keys()).includes(name))return false;
    try{
        const cache=await caches.open(name),response=await cache.match(MANIFEST);
        if(!response)return false;
        const manifest=await readManifest(response);
        await validateManifest(manifest,name.slice(PREFIX.length));
        for(let i=0;i<manifest.assets.length;i+=4){
            const results=await Promise.allSettled(manifest.assets.slice(i,i+4).map(async entry=>checkResponse(await cache.match(entry.url),entry)));
            if(results.some(result=>result.status==='rejected'))return false;
        }
        return true;
    }catch{return false;}
}
async function populateExactShell(name){
    // Reinstallation can reuse a completely verified exact generation even
    // without network access. No trust in the marker or a different bundle.
    const exists=(await caches.keys()).includes(name);
    if(exists&&await verifiedCache(name))return;
    const options={cache:'no-store',credentials:'omit',redirect:'error'};
    const response=await fetch(MANIFEST,options);
    if(!response.ok||response.redirected)throw Error('Shell manifest unavailable');
    const manifest=await readManifest(response);
    await validateManifest(manifest,name.slice(PREFIX.length));
    // A reinstall of an exact known bundle must never erase the fallback
    // cache if its network fetch fails. Preserve existing caches even if damaged.
    const cache=await caches.open(name);
    try{
        for(let i=0;i<manifest.assets.length;i+=4){
            // Wait for every batch member before rollback, even when one fails.
            const results=await Promise.allSettled(manifest.assets.slice(i,i+4).map(async entry=>{
                const item=await verifiedAssetResponse(await fetch(entry.url,options),entry);
                await cache.put(entry.url,item);
            }));
            if(results.some(x=>x.status==='rejected'))throw Error('Incomplete shell download');
        }
        await cache.put(MANIFEST,new Response(JSON.stringify(manifest),{headers:{'Content-Type':'application/json'}}));
    }catch(error){if(!exists)await caches.delete(name);throw error;}
}
// No skipWaiting(): activation follows the normal worker lifecycle.
self.addEventListener('install',event=>event.waitUntil(populateExactShell(CACHE)));
self.addEventListener('activate',event=>event.waitUntil((async()=>{
    // Only caches with a previous activation record qualify for rollback.
    // An unactivated waiting worker may have downloaded a newer shell.
    const names=await caches.keys(),activated=[];
    let previous=null;
    for(const name of names.filter(n=>n!==CACHE&&/^kidontrack-shell-[a-f0-9]{64}$/.test(n)).reverse()){
        const target=await readMarker(await (await caches.open(name)).match(SELECTION));
        if(!target)continue;
        activated.push(name);
        if(!previous&&target!==CACHE&&names.includes(target)&&await verifiedCache(target))previous=target;
    }
    const currentOk=await verifiedCache(CACHE);
    if(!currentOk&&!previous)throw Error('No verified shell available');
    const chosen=currentOk?CACHE:previous;
    const cache=await caches.open(CACHE);
    await cache.put(SELECTION,new Response(chosen));
    selectedShell=Promise.resolve(chosen);
    await self.clients.claim();
    for(const name of activated)if(name!==previous)await caches.delete(name);
    // Keep an unmarked legacy or waiting cache: it is not eligible for rollback.
    // Never touch IndexedDB, localStorage or unsynchronized operations.
})()));
async function readSelection(){
    if(!(await caches.keys()).includes(CACHE))return null;
    const cache=await caches.open(CACHE);
    return readMarker(await cache.match(SELECTION));
}
async function selected(){
    if(!selectedShell)selectedShell=readSelection();
    const pending=selectedShell;
    let name=null;
    try{return name=await pending;}
    finally{if(!name&&selectedShell===pending)selectedShell=null;}
}
async function freshRoot(event){
    // Only a new root navigation with no older document may choose a shell.
    if(event.request.mode!=='navigate'||event.clientId)return false;
    const url=new URL(event.request.url);
    if(url.pathname+url.search!=='/')return false;
    const windows=await self.clients.matchAll({type:'window',includeUncontrolled:true});
    return !windows.some(client=>client.id!==event.resultingClientId);
}
async function readyShell(event,name){
    // A surviving HTML document is not a complete cold-start shell.
    // Audit all exact-generation bytes before exposing the new root.
    if(!name||!(await caches.keys()).includes(name))return recoverSelection(event,name);
    if(await freshRoot(event)&&!await verifiedCache(name))return recoverSelection(event,name);
    return name;
}
async function recoverSelection(event,known){
    // Never switch versions underneath a live page.
    if(!await freshRoot(event))return null;
    if(!recoveringShell){
        recoveringShell=(async()=>{
            // Respect a surviving rollback pointer even if its cache is gone.
            // Otherwise recover only this active worker's pinned bundle.
            const name=known||await readSelection()||CACHE;
            if(!(await caches.keys()).includes(name)||!await verifiedCache(name))await populateExactShell(name);
            if(!await verifiedCache(name))return null;
            const metadata=await caches.open(CACHE);
            await metadata.put(SELECTION,new Response(name));
            selectedShell=Promise.resolve(name);
            return name;
        })();
    }
    const pending=recoveringShell;
    try{return await pending;}
    finally{if(recoveringShell===pending)recoveringShell=null;}
}
const unavailable=()=>new Response('Cached interface unavailable; reconnect and reopen KidOnTrack.',{status:503});
// The server may decode percent-escaped separators/names and collapse empty
// or dot segments before resolving a static file. Such aliases are not signed
// URLs. Intercept and refuse ambiguous public paths, including encoded prefixes.
function publicAssetPath(path){
    return path==='/'||path==='/manifest.webmanifest'||path.startsWith('/static/');
}
function classifyAssetPath(path){
    let decoded;
    try{decoded=decodeURIComponent(path);}catch{return publicAssetPath(path)?'deny':'other';}
    const parts=[];
    for(const part of decoded.replace(/\\/g,'/').split('/')){
        if(!part||part==='.')continue;
        if(part==='..')parts.pop();else parts.push(part);
    }
    const normalized='/'+parts.join('/');
    if(!publicAssetPath(path)&&!publicAssetPath(normalized))return 'other';
    return normalized===path?'asset':'deny';
}
self.addEventListener('fetch',event=>{
    const u=new URL(event.request.url);
    if(event.request.method!=='GET'||u.origin!==self.location.origin)return;
    const classification=classifyAssetPath(u.pathname);
    if(classification==='other')return;
    if(classification==='deny'||!safeAsset(u.pathname+u.search)){event.respondWith(unavailable());return;}
    if(u.pathname===MANIFEST)return;
    event.respondWith((async()=>{
        try{
            const name=await readyShell(event,await selected());
            if(!name)return unavailable();
            const cache=await caches.open(name);
            const expected=name.slice(PREFIX.length);
            const options={cache:'no-store',credentials:'omit',redirect:'error'};
            let manifest;
            try{
                manifest=await readManifest(await cache.match(MANIFEST));
                await validateManifest(manifest,expected);
            }catch{
                const response=await fetch(MANIFEST,options);
                if(!response.ok||response.redirected)throw Error('Manifest unavailable');
                manifest=await readManifest(response);
                await validateManifest(manifest,expected);
                await cache.put(MANIFEST,new Response(JSON.stringify(manifest),{headers:{'Content-Type':'application/json'}}));
            }
            const entry=manifest.assets.find(x=>x.url===u.pathname+u.search);
            if(entry){
                try{
                    return await verifiedAssetResponse(await cache.match(event.request),entry);
                }catch{
                    // Repair only the exact pinned bytes. An updated server may
                    // serve different data under the same URL; reject it.
                    const response=await verifiedAssetResponse(await fetch(entry.url,options),entry);
                    await cache.put(entry.url,response.clone());
                    return response;
                }
            }
            // A version mismatch for a known shell path is not an optional
            // resource. Do not mix scripts from a different version.
            const path=inventoryPath(u.pathname);
            if(path!==null&&manifest.assets.some(x=>inventoryPath(x.url)===path))return unavailable();
            return await fetch(event.request);
        }catch{return unavailable();}
    })());
});
self.addEventListener('push',e=>{let v={};try{v=e.data.json()}catch{}e.waitUntil(self.registration.showNotification('KidOnTrack',{body:v.body||'KidOnTrack',icon:'/static/icon-192.png',tag:'kot-'+(v.job||'generic'),data:{job:v.job},actions:v.job?[{action:'snooze',title:v.snooze||'10 min'}]:[]}))});
// Bind a background 401 to the exact pre-request IDB generation. The
// worker cannot read localStorage and must never manufacture an account.
function workerRevocationBinding(raw){
    const user=raw?.user;
    if(!raw||typeof raw.generation!=='string'||!/^[A-Za-z0-9_-]{1,128}$/.test(raw.generation)||
        !Number.isSafeInteger(user?.id)||user.id<1||!['child','parent'].includes(user.role)||user.scoped||
        raw.window?.protocol!==1||raw.window.user_id!==user.id||raw.window.expires_at==='1970-01-01T00:00:00Z'||
        raw.revocation_marker!==undefined)return null;
    return {generation:raw.generation,id:user.id,role:user.role};
}
function workerRevocationUUID(){
    if(typeof crypto.randomUUID==='function')return crypto.randomUUID();
    const b=crypto.getRandomValues(new Uint8Array(16));b[6]=(b[6]&15)|64;b[8]=(b[8]&63)|128;
    const h=Array.from(b,v=>v.toString(16).padStart(2,'0')).join('');
    return h.slice(0,8)+'-'+h.slice(8,12)+'-'+h.slice(12,16)+'-'+h.slice(16,20)+'-'+h.slice(20);
}
async function workerRevocationState(binding=null){
    if(!self.indexedDB)return null;
    let db;
    try{
        db=await new Promise(resolve=>{
            let done=false;
            const finish=value=>{if(done){value?.close();return;}done=true;clearTimeout(timer);resolve(value);};
            const timer=setTimeout(()=>finish(null),2000);
            let request;
            try{request=indexedDB.open('kot-offline-window-v1',1);}
            catch{finish(null);return;}
            request.onupgradeneeded=()=>request.transaction.abort();
            request.onsuccess=()=>finish(request.result);
            request.onerror=()=>finish(null);request.onblocked=()=>finish(null);
        });
        if(!db)return null;
        return await new Promise(resolve=>{
            const tx=db.transaction('state',binding?'readwrite':'readonly'),store=tx.objectStore('state'),req=store.get('current');
            let result=null,done=false;
            const finish=value=>{if(done)return;done=true;clearTimeout(timer);resolve(value);};
            const timer=setTimeout(()=>{try{tx.abort()}catch{}finish(null)},2000);
            req.onsuccess=()=>{
                const current=workerRevocationBinding(req.result);
                if(!binding){result=current;return;}
                if(!current||current.generation!==binding.generation||current.id!==binding.id||current.role!==binding.role)return;
                try{
                    const marker='revoked:'+workerRevocationUUID()+':'+binding.generation;
                    store.put({...req.result,revocation_marker:marker},'current');
                    result=current;
                }catch{tx.abort();}
            };
            tx.oncomplete=()=>finish(result);
            tx.onerror=()=>finish(null);tx.onabort=()=>finish(null);
        });
    }catch{return null;}
    finally{db?.close();}
}
self.addEventListener('notificationclick',e=>{
    e.notification.close();
    e.waitUntil((async()=>{
        let revoked=null,check=false;
        if(e.action==='snooze'&&e.notification.data?.job){
            const binding=await workerRevocationState();
            try{
                const r=await fetch('/api/reminders/snooze/'+Number(e.notification.data.job),{method:'POST',
                    headers:{'X-KidOnTrack':'1','Content-Type':'application/json'},body:JSON.stringify({minutes:10}),
                    cache:'no-store',redirect:'error'});
                if(r.ok)return;
                if(r.status===401){check=true;if(binding)revoked=await workerRevocationState(binding);}
            }catch{}
        }
        const clientsList=await clients.matchAll({type:'window',includeUncontrolled:true});
        if(check)for(const client of clientsList)client.postMessage({kind:'kot-session-check',binding:revoked});
        if(clientsList.length)await clientsList[0].focus();else await clients.openWindow('/');
    })());
});
