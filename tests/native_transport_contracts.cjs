'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync(process.argv[2]||require('node:path').join(__dirname,'../kidontrack/static/native-transport.js'),'utf8');
const {webcrypto}=require('node:crypto');
const original=()=>{};
function make(enabled,handler){
    const window={__kotIOSNativeTransport:enabled,fetch:original,webkit:{messageHandlers:{kotTransport:{postMessage:handler}}}};
    const ctx={window,Headers,Response,Uint8Array,atob,DOMException,crypto:webcrypto};
    return {window,transport:vm.runInNewContext(source+'\nKotNativeTransport',ctx)};
}
(async()=>{
    let calls=[];
    const native=make(true,async message=>{calls.push(message);return {status:200,type:'application/json',body:Buffer.from('{"ok":true}').toString('base64')}});
    const legacy=make(false,()=>{throw Error('must not call')});
    assert.equal(legacy.window.fetch,original);assert.equal(await legacy.transport.ready(),true);
    assert.deepEqual(await (await native.window.fetch('/api/me')).json(),{ok:true});
    assert.equal(calls[0].csrf,false);assert.equal(calls[0].body,null);
    await native.window.fetch('/api/occurrences/1',{method:'PUT',headers:{'X-KidOnTrack':'1','Cookie':'must not forward'},body:'{"completed":true}'});
    assert.deepEqual(JSON.parse(JSON.stringify(calls[1])),{kind:'fetch',target:'/api/occurrences/1',method:'PUT',csrf:true,body:'{"completed":true}'});
    for(const target of ['https://other.invalid/api/me','//other.invalid/api/me','/api/me#x',{}])await assert.rejects(native.window.fetch(target));
    await assert.rejects(native.window.fetch('/api/me',{method:'POST',body:new Uint8Array([1])}));
    const controller=new AbortController();controller.abort();await assert.rejects(native.window.fetch('/api/me',{signal:controller.signal}),e=>e.name==='AbortError');
    assert.equal(calls.length,2);
    const pending=make(true,()=>new Promise(()=>{})), abort=new AbortController();const request=pending.window.fetch('/api/me',{signal:abort.signal});abort.abort();await assert.rejects(request,e=>e.name==='AbortError');
    const noBody=make(true,async()=>({status:204,type:'text/plain',body:''}));assert.equal((await noBody.window.fetch('/api/me')).status,204);
    const rejected=make(true,async()=>({status:302,type:'text/plain',body:''}));await assert.rejects(rejected.window.fetch('/api/me'));
    const broken=make(true,async()=>({status:200,type:'text/plain',body:'!'}));await assert.rejects(broken.window.fetch('/api/me'));
    assert.equal(await native.transport.ready(),false);
    const androidCalls=[];
    const bridge={postMessage(text){
        const message=JSON.parse(text);androidCalls.push(message);
        queueMicrotask(()=>bridge.onmessage({data:JSON.stringify(message.target==='/api/failure'?{id:message.id,error:'native failure'}:{id:message.id,result:{status:200,type:'application/json',body:Buffer.from('{"ok":true}').toString('base64')}})}));
    }};
    const androidWindow={__kotAndroidNativeTransport:true,KotTransport:bridge,fetch:async target=>new Response(target)};
    const androidTransport=vm.runInNewContext(source+'\nKotNativeTransport',{window:androidWindow,Headers,Response,Uint8Array,atob,DOMException,crypto:webcrypto,setTimeout,clearTimeout});
    assert.equal(await (await androidWindow.fetch('/static/locales/manifest.json')).text(),'/static/locales/manifest.json');
    assert.equal(androidCalls.length,0);
    const responses=await Promise.all([androidWindow.fetch('/api/me'),androidWindow.fetch('/api/options')]);
    for(const response of responses)assert.deepEqual(await response.json(),{ok:true});
    assert.equal(androidCalls.length,2);assert.notEqual(androidCalls[0].id,androidCalls[1].id);
    await assert.rejects(androidWindow.fetch('/api/failure'));
    await assert.rejects(androidWindow.fetch('https://elsewhere.invalid/api/me'));
    assert.equal(await androidTransport.ready(),false);
    console.log('Native transport adapter contracts PASS (iOS and Android mocks; storage unavailable fails closed)');
})().catch(error=>{console.error(error);process.exitCode=1});
