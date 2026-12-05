'use strict';
// Signed native documents opt in at document start. Other clients retain browser fetch.
const KotNativeTransport=(()=>{
    const androidBackup=window.__kotAndroidBackup===true;
    const iosBackup=window.__kotIOSNativeTransport===true;
    const windowsBackup=window.__kotWindowsBackup===true;
    let pendingBackup=null,backupSequence=0,windowsBase=null,windowsSequence=0;
    function windowsId(){
        // A fresh document cannot reuse an old document's reply/cancel IDs.
        if(windowsBase===null){
            const words=window.crypto.getRandomValues(new Uint32Array(2));
            windowsBase=((words[0]&255)*4294967296+words[1])*4096;
        }
        if(windowsSequence>=4095)throw TypeError('Native export sequence exhausted');
        return windowsBase+(++windowsSequence);
    }
    async function exportBackup(userId){
        if(!Number.isSafeInteger(userId)||userId<1||pendingBackup)throw TypeError('Invalid native export');
        if(iosBackup){
            const bridge=window.webkit?.messageHandlers?.kotTransport;
            if(!bridge)throw TypeError('Native export unavailable');
            pendingBackup={};
            try{return await bridge.postMessage({kind:'backupExport',userId});}
            finally{pendingBackup=null;}
        }
        if(windowsBackup){
            const bridge=window.chrome?.webview;
            if(!bridge)throw TypeError('Native export unavailable');
            const id=windowsId();
            return new Promise((resolve,reject)=>{
                let timer;
                const request={id,cancel:()=>abandon('cancelled')};
                function finish(status,error){
                    if(pendingBackup!==request)return;
                    pendingBackup=null;
                    clearTimeout(timer);
                    try{bridge.removeEventListener('message',receive)}catch{}
                    if(error)reject(error);else resolve(status);
                }
                function abandon(status){
                    if(pendingBackup!==request)return;
                    // Retire this exact request before sending cancel; even a
                    // synchronous late success must not win the timeout.
                    finish(status);
                    try{bridge.postMessage({kind:'cancel',id})}catch{}
                }
                function receive(event){
                    const result=event.data;
                    if(pendingBackup!==request||result?.kind!=='kotBackup'||result.id!==id)return;
                    finish(['saved','cancelled','failed','unauthorized'].includes(result.status)?result.status:'failed');
                }
                pendingBackup=request;
                try{
                    bridge.addEventListener('message',receive);
                    // Native deadline is 15 minutes; leave a bounded reply grace.
                    timer=setTimeout(()=>abandon('failed'),16*60*1000);
                    bridge.postMessage({kind:'export',id,userId});
                }catch(error){finish('failed',error);}
            });
        }
        if(!androidBackup||!window.KotBackup)throw TypeError('Native export unavailable');
        const bridge=window.KotBackup,id=++backupSequence;
        return new Promise((resolve,reject)=>{
            pendingBackup={id,resolve,reject};
            bridge.onmessage=event=>{
                try{
                    const result=JSON.parse(event.data),request=pendingBackup;
                    if(!request||result.id!==request.id)return;
                    pendingBackup=null;resolve(result.status);
                }catch{}
            };
            try{bridge.postMessage(JSON.stringify({kind:'export',id,userId}));}
            catch(error){pendingBackup=null;reject(error);}
        });
    }
    function cancelBackup(){
        if(!pendingBackup)return;
        try{
            if(iosBackup)Promise.resolve(window.webkit?.messageHandlers?.kotTransport?.postMessage({kind:'cancelBackup'})).catch(()=>{});
            else if(windowsBackup)pendingBackup.cancel();
            else window.KotBackup?.postMessage(JSON.stringify({kind:'cancel'}));
        }catch{}
    }
    const android=window.__kotAndroidNativeTransport===true;
    const enabled=android||window.__kotIOSNativeTransport===true;
    if(!enabled)return {ready:async()=>true,exportBackup,cancelBackup};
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
    const MAX_BYTES=16*1024*1024, CHUNK=16384;
    function decodeNativeBody(encoded){
        if(typeof encoded!=='string'||encoded.length>4*Math.ceil(MAX_BYTES/3)||encoded.length%4)throw TypeError('Invalid native response');
        const padding=encoded.endsWith('==')?2:encoded.endsWith('=')?1:0;
        const size=encoded.length/4*3-padding;
        if(size<0||size>MAX_BYTES)throw TypeError('Invalid native response');
        const bytes=new Uint8Array(size);
        let offset=0;
        for(let i=0;i<encoded.length;i+=CHUNK){
            const part=encoded.slice(i,i+CHUNK),last=i+part.length===encoded.length;
            if(!(last?/^[A-Za-z0-9+/]*={0,2}$/:/^[A-Za-z0-9+/]+$/).test(part))throw TypeError('Invalid native response');
            const decoded=atob(part);
            if(offset+decoded.length>size)throw TypeError('Invalid native response');
            for(let j=0;j<decoded.length;j++)bytes[offset++]=decoded.charCodeAt(j);
        }
        if(offset!==size)throw TypeError('Invalid native response');
        return bytes;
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
            if(!result||!Number.isInteger(result.status)||result.status<200||result.status>599||(result.status>=300&&result.status<400)||typeof result.type!=='string'||!result.type.length||result.type.length>256||!/^[ -~]+$/.test(result.type))throw TypeError('Native response unavailable');
            const empty=method==='HEAD'||[204,205].includes(result.status);
            if(empty&&result.body!=='')throw TypeError('Invalid native response');
            const bytes=decodeNativeBody(result.body);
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
    return {ready,exportBackup,cancelBackup};
})();
