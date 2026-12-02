'use strict';
// BUNDLE_ID is injected by the server from the immutable, hashed shell inventory.
// The new worker waits until old windows close. Never force a reload of a form.
const CACHE='kidontrack-shell-'+BUNDLE_ID;
const MANIFEST='/web-bundle.json';
const hex=bytes=>Array.from(new Uint8Array(bytes),b=>b.toString(16).padStart(2,'0')).join('');
function safeAsset(url){
    if(typeof url!=='string'||!url.startsWith('/')||url.startsWith('//'))return false;
    const u=new URL(url,self.location.origin);
    return u.origin===self.location.origin&&!u.hash&&(u.pathname==='/'||u.pathname==='/manifest.webmanifest'||u.pathname.startsWith('/static/'));
}
self.addEventListener('install',event=>event.waitUntil((async()=>{
    const options={cache:'no-store',credentials:'omit',redirect:'error'};
    const response=await fetch(MANIFEST,options);
    if(!response.ok)throw Error('Shell manifest unavailable');
    const manifest=await response.json();
    if(manifest.protocol!==1||manifest.bundle_id!==BUNDLE_ID||!Array.isArray(manifest.assets)||manifest.assets.length>256||!manifest.assets.length)
        throw Error('Shell manifest mismatch');
    const seen=new Set();
    let total=0;
    for(const entry of manifest.assets){
        if(!safeAsset(entry.url)||seen.has(entry.url)||!Number.isInteger(entry.bytes)||entry.bytes<0||!/^[a-f0-9]{64}$/.test(entry.sha256))
            throw Error('Invalid shell inventory');
        total+=entry.bytes;seen.add(entry.url);
    }
    if(!seen.has('/')||total>8*1024*1024)throw Error('Invalid shell size');
    const cache=await caches.open(CACHE);
    try{
        for(let i=0;i<manifest.assets.length;i+=4){
            // Wait for every batch member before rollback, even when one fails.
            const results=await Promise.allSettled(manifest.assets.slice(i,i+4).map(async entry=>{
                const item=await fetch(entry.url,options);
                if(!item.ok||item.redirected)throw Error('Shell resource unavailable');
                const bytes=await item.clone().arrayBuffer();
                if(bytes.byteLength!==entry.bytes||hex(await crypto.subtle.digest('SHA-256',bytes))!==entry.sha256)
                    throw Error('Shell integrity check failed');
                await cache.put(entry.url,item);
            }));
            if(results.some(x=>x.status==='rejected'))throw Error('Incomplete shell download');
        }
        await cache.put(MANIFEST,new Response(JSON.stringify(manifest),{headers:{'Content-Type':'application/json'}}));
    }catch(error){await caches.delete(CACHE);throw error;}
    // No skipWaiting(): activation follows the normal worker lifecycle.
})()));
self.addEventListener('activate',event=>event.waitUntil((async()=>{
    const cache=await caches.open(CACHE);
    if(!await cache.match(MANIFEST))throw Error('Shell not installed');
    await self.clients.claim();
    for(const name of await caches.keys()){
        if(name!==CACHE&&(name.startsWith('myroutine-shell-')||name.startsWith('kidontrack-shell-')))
            await caches.delete(name);
    }
})()));
self.addEventListener('fetch',event=>{
    const u=new URL(event.request.url);
    if(event.request.method!=='GET'||u.origin!==self.location.origin||!safeAsset(u.pathname+u.search))return;
    if(u.pathname===MANIFEST)return;
    event.respondWith((async()=>{
        const cache=await caches.open(CACHE);
        const hit=await cache.match(event.request);
        if(hit)return hit;
        const manifestResponse=await cache.match(MANIFEST);
        const manifest=manifestResponse?await manifestResponse.json():null;
        if(manifest?.assets.some(x=>x.url===u.pathname+u.search))
            return new Response('Cached interface unavailable; reconnect and reopen KidOnTrack.',{status:503});
        return fetch(event.request);
    })());
});
self.addEventListener('push',e=>{let v={};try{v=e.data.json()}catch{}e.waitUntil(self.registration.showNotification('KidOnTrack',{body:v.body||'KidOnTrack',icon:'/static/icon-192.png',tag:'kot-'+(v.job||'generic'),data:{job:v.job},actions:v.job?[{action:'snooze',title:v.snooze||'10 min'}]:[]}))});
self.addEventListener('notificationclick',e=>{e.notification.close();e.waitUntil((async()=>{if(e.action==='snooze'&&e.notification.data?.job){try{const r=await fetch('/api/reminders/snooze/'+Number(e.notification.data.job),{method:'POST',headers:{'X-KidOnTrack':'1','Content-Type':'application/json'},body:JSON.stringify({minutes:10})});if(r.ok)return}catch{}}const clientsList=await clients.matchAll({type:'window',includeUncontrolled:true});if(clientsList.length)await clientsList[0].focus();else await clients.openWindow('/')})())});
