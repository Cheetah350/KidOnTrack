'use strict';
// Signed native documents opt in at document start. Other clients retain browser fetch.
const KotNativeTransport=(()=>{
    const android=window.__kotAndroidNativeTransport===true;
    const enabled=android||window.__kotIOSNativeTransport===true;
    if(!enabled)return {ready:async()=>true};
    const browserFetch=window.fetch.bind(window);
    const bridge=android?window.KotTransport:window.webkit?.messageHandlers?.kotTransport;
    let call=message=>bridge.postMessage(message);
    if(android&&bridge){
        let sequence=0;
        const pending=new Map();
        bridge.onmessage=event=>{
            try{
                const response=JSON.parse(event.data),request=pending.get(response.id);
                if(!request)return;
                pending.delete(response.id);clearTimeout(request.timer);
                if(response.error)request.reject(TypeError('Native HTTPS unavailable'));else request.resolve(response.result);
            }catch{}
        };
        call=message=>new Promise((resolve,reject)=>{
            if(pending.size>=9){reject(TypeError('Native transport busy'));return}
            const id=++sequence;
            const timer=setTimeout(()=>{pending.delete(id);reject(TypeError('Native HTTPS timeout'))},45000);
            pending.set(id,{resolve,reject,timer});
            try{bridge.postMessage(JSON.stringify({...message,id}))}
            catch(error){pending.delete(id);clearTimeout(timer);reject(error)}
        });
    }
    async function fetchNative(target,options={}){
        if(typeof target!=='string'||!target.startsWith('/')||target.startsWith('//')||target.includes('#')||!bridge)throw TypeError('Native request unavailable');
        if(android&&!target.startsWith('/api/'))return browserFetch(target,options);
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
        if(!readiness){
            let expired=false,timer;
            const deadline=new Promise(resolve=>{timer=setTimeout(()=>{expired=true;resolve(false)},12000)});
            const probe=(async()=>{
                let key,db;
                try{
                    // Accessors themselves may throw SecurityError on an opaque origin.
                    if(!bridge||!window.indexedDB||!crypto.getRandomValues)return false;
                    const random=crypto.getRandomValues(new Uint8Array(16));
                    key='kot-native-probe-'+Array.from(random,n=>n.toString(16).padStart(2,'0')).join('');
                    localStorage.setItem(key,key);
                    if(localStorage.getItem(key)!==key)return false;
                    db=await new Promise((resolve,reject)=>{
                        const req=indexedDB.open('kot-native-storage-probe-v1',1);
                        req.onupgradeneeded=()=>req.result.createObjectStore('probe');
                        req.onsuccess=()=>{if(expired){req.result.close();reject(Error('Storage timeout'))}else resolve(req.result)};
                        req.onerror=()=>reject(req.error);req.onblocked=()=>reject(Error('Storage blocked'));
                    });
                    if(expired)return false;
                    await new Promise((resolve,reject)=>{
                        const tx=db.transaction('probe','readwrite'), store=tx.objectStore('probe');store.put(key,key);
                        tx.oncomplete=resolve;tx.onerror=()=>reject(tx.error);tx.onabort=()=>reject(tx.error);
                    });
                    if(expired)return false;
                    await new Promise((resolve,reject)=>{
                        const tx=db.transaction('probe','readwrite'),store=tx.objectStore('probe'), req=store.get(key);
                        req.onsuccess=()=>{if(req.result!==key){tx.abort();return}store.delete(key)};
                        tx.oncomplete=resolve;tx.onerror=()=>reject(tx.error);tx.onabort=()=>reject(tx.error);
                    });
                    return !expired&&await call({kind:'storageReady'})===true&&!expired;
                }catch{return false}finally{try{if(key)localStorage.removeItem(key)}catch{}db?.close()}
            })();
            readiness=Promise.race([probe,deadline]).finally(()=>clearTimeout(timer));
        }
        return readiness;
    }
    return {ready};
})();
