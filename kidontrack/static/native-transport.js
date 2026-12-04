'use strict';
// Only the signed iOS document receives the native transport flag at document
// start. The normal PWA and same-origin Android/Windows fetch stay untouched.
const KotNativeTransport=(()=>{
    const enabled=window.__kotIOSNativeTransport===true;
    if(!enabled)return {ready:async()=>true};
    const bridge=window.webkit?.messageHandlers?.kotTransport;
    const call=message=>bridge.postMessage(message);
    async function fetchNative(target,options={}){
        if(typeof target!=='string'||!target.startsWith('/')||target.startsWith('//')||target.includes('#')||!bridge)throw TypeError('Native request unavailable');
        const method=(options.method||'GET').toUpperCase(), headers=new Headers(options.headers);
        if(options.body!=null&&typeof options.body!=='string')throw TypeError('Native request body unsupported');
        const signal=options.signal;
        if(signal?.aborted)throw new DOMException('Aborted','AbortError');
        let stop;
        try{
            const pending=call({kind:'fetch',target,method,csrf:headers.get('X-KidOnTrack')==='1',body:options.body??null});
            const result=signal?await Promise.race([pending,new Promise((_,reject)=>{stop=()=>reject(new DOMException('Aborted','AbortError'));signal.addEventListener('abort',stop,{once:true});if(signal.aborted)stop()})]):await pending;
            if(!result||!Number.isInteger(result.status)||result.status<200||result.status>599||(result.status>=300&&result.status<400)||typeof result.body!=='string'||result.body.length>22369624||typeof result.type!=='string')throw TypeError('Native response unavailable');
            const decoded=atob(result.body), bytes=Uint8Array.from(decoded,c=>c.charCodeAt(0));
            const empty=method==='HEAD'||[204,205].includes(result.status);
            if(empty&&bytes.length)throw TypeError('Invalid native response');
            return new Response(empty?null:bytes,{status:result.status,headers:{'Content-Type':result.type,'Cache-Control':'no-store'}});
        }finally{if(stop)signal.removeEventListener('abort',stop)}
    }
    window.fetch=fetchNative;
    let readiness;
    function ready(){
        if(!readiness)readiness=(async()=>{
            if(!bridge||!window.indexedDB||!crypto.getRandomValues)return false;
            // Fail closed on a provider without storage support for custom
            // origins. This tests live access, not reboot durability.
            const random=crypto.getRandomValues(new Uint8Array(16));
            const key='kot-native-probe-'+Array.from(random,n=>n.toString(16).padStart(2,'0')).join('');
            let db;
            try{
                localStorage.setItem(key,key);
                if(localStorage.getItem(key)!==key)return false;
                db=await new Promise((resolve,reject)=>{
                    const req=indexedDB.open('kot-native-storage-probe-v1',1);
                    req.onupgradeneeded=()=>req.result.createObjectStore('probe');
                    req.onsuccess=()=>resolve(req.result);req.onerror=()=>reject(req.error);req.onblocked=()=>reject(Error('Storage blocked'));
                });
                await new Promise((resolve,reject)=>{
                    const tx=db.transaction('probe','readwrite'), store=tx.objectStore('probe');store.put(key,key);
                    tx.oncomplete=resolve;tx.onerror=()=>reject(tx.error);tx.onabort=()=>reject(tx.error);
                });
                await new Promise((resolve,reject)=>{
                    const tx=db.transaction('probe','readwrite'),store=tx.objectStore('probe'), req=store.get(key);
                    req.onsuccess=()=>{if(req.result!==key){tx.abort();return}store.delete(key)};
                    tx.oncomplete=resolve;tx.onerror=()=>reject(tx.error);tx.onabort=()=>reject(tx.error);
                });
                return await call({kind:'storageReady'})===true;
            }catch{return false}finally{try{localStorage.removeItem(key)}catch{}db?.close()}
        })();
        return readiness;
    }
    return {ready};
})();
