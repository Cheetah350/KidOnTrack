'use strict';
// Exact signed UI fragments and bridge adapter; storage/network/OS picker doubles.
async function run(appSource,transportSource){
    let passed=0;
    const ok=(v,m)=>{if(!v)throw Error(m||'assertion')};
    const equal=(a,b,m)=>ok(JSON.stringify(a)===JSON.stringify(b),m||'mismatch');
    async function rejects(fn){let failed=false;try{await fn()}catch{failed=true}ok(failed,'expected refusal')}
    const frag=appSource.slice(appSource.indexOf('function apiGeneration()'),appSource.indexOf('let authenticating=false;'));
    const ui=new Function('globalThis','bridge','handler','state','fetch','toast','URL','document',
        'let me=state.user,apiSessionEpoch=0,today="2026-12-05";const localStorage={getItem:()=>state.generation},tr=x=>x,AdminConnection={requireOnline:async()=>{}},KotNativeTransport=bridge,setTimeout=fn=>fn();async function sessionExpired(){state.locked++;state.generation="revoked";apiSessionEpoch++;me=null;}'+frag+
        'return {downloadBackup};');
    for(const mode of ['ios','android','private','windows','web']){
        for(const status of ['saved','cancelled','failed','unauthorized','stale']){
            const state={user:{id:4,role:'parent'},generation:'g',locked:0,calls:[],notices:[],downloads:[]};
            const flags=mode==='ios'?{__kotIOSNativeTransport:true}:mode==='android'?{__kotAndroidBackup:true}:mode==='private'?{__kotAndroidNativeTransport:true}:mode==='windows'?{__kotWindowsBackup:true}:{};
            const bridge={exportBackup:async id=>{state.calls.push(['native',id]);if(status==='stale')state.generation='other';return status}};
            const fetch=async(p)=>{state.calls.push(['fetch',p]);if(status==='stale')state.generation='other';
                return {status:status==='unauthorized'?401:status==='failed'?503:200,ok:['saved','cancelled','stale'].includes(status),redirected:false,
                    headers:{get:()=> 'application/octet-stream'},blob:async()=> 'blob'};};
            const x=ui(flags,bridge,null,state,fetch,m=>state.notices.push(m),{createObjectURL:()=> 'fixture',revokeObjectURL:()=>{}},
                {createElement:()=>({click(){state.downloads.push(this.download)}})});
            const success=status==='saved'||mode==='web'&&status==='cancelled';
            if(success||status==='cancelled')await x.downloadBackup();else await rejects(()=>x.downloadBackup());
            equal(state.calls,[[mode==='web'?'fetch':'native',mode==='web'?'/api/backup':4]],'wrong route or repeated dispatch');
            equal(state.notices.length,success?1:0,'false success notice');
            equal(state.downloads.length,mode==='web'&&success?1:0,'native leaked Blob');
            equal(state.locked,status==='unauthorized'?1:0,'incorrect 401 barrier');
            passed++;
        }
    }
    // Real adapter logic; native request/reply transport is the double.
    const factory=new Function('window','setTimeout','clearTimeout',transportSource+'\nreturn KotNativeTransport;');
    const entropy={getRandomValues:words=>{words.fill(0);return words}};
    {
        const calls=[];
        const bridge={postMessage(text){calls.push(JSON.parse(text));}};
        const w={__kotAndroidBackup:true,fetch:()=>{},KotBackup:bridge};
        const t=factory(w),first=t.exportBackup(9);
        equal(calls,[{kind:'export',id:1,userId:9}]);
        await rejects(()=>t.exportBackup(9));
        bridge.onmessage({data:JSON.stringify({id:99,status:'saved'})});
        t.cancelBackup();equal(calls.at(-1),{kind:'cancel'});
        bridge.onmessage({data:JSON.stringify({id:1,status:'cancelled'})});
        equal(await first,'cancelled');passed++;
        const second=t.exportBackup(9);bridge.onmessage({data:JSON.stringify({id:1,status:'saved'})});
        bridge.onmessage({data:JSON.stringify({id:2,status:'unauthorized'})});
        equal(await second,'unauthorized');passed++;
        for(const id of [true,'9',0,-1,1.5,Number.MAX_SAFE_INTEGER+1]){await rejects(()=>t.exportBackup(id));passed++}
        equal(calls.length,3);
    }
    {
        const calls=[];let reply;
        const w={__kotIOSNativeTransport:true,fetch:()=>{},webkit:{messageHandlers:{kotTransport:{
            postMessage(message){calls.push(message);if(message.kind==='cancelBackup')return Promise.resolve(true);return new Promise(resolve=>reply=resolve);}
        }}}};
        const t=factory(w),request=t.exportBackup(7);
        equal(calls,[{kind:'backupExport',userId:7}]);await rejects(()=>t.exportBackup(7));
        t.cancelBackup();equal(calls.at(-1),{kind:'cancelBackup'});reply('saved');equal(await request,'saved');passed++;
    }
    {
        const calls=[],listeners=new Set();
        const bridge={postMessage(message){calls.push(message)},addEventListener(name,fn){equal(name,'message');listeners.add(fn)},removeEventListener(name,fn){equal(name,'message');listeners.delete(fn)}};
        const emit=data=>{for(const fn of [...listeners])fn({data})};
        const timers=new Map();let sequence=0;
        const setTimer=(fn,delay)=>{equal(delay,16*60*1000);timers.set(++sequence,fn);return sequence};
        const clearTimer=id=>timers.delete(id);
        const window={__kotWindowsBackup:true,fetch:()=>{},chrome:{webview:bridge},crypto:entropy};
        const t=factory(window,setTimer,clearTimer);
        const first=t.exportBackup(9);equal(calls,[{kind:'export',id:1,userId:9}]);
        await rejects(()=>t.exportBackup(9));emit({kind:'other',id:1,status:'saved'});emit({kind:'kotBackup',id:99,status:'saved'});
        equal(listeners.size,1);t.cancelBackup();equal(calls.at(-1),{kind:'cancel',id:1});
        equal(await first,'cancelled');equal(listeners.size,0);equal(timers.size,0);passed++;
        const second=t.exportBackup(9);emit({kind:'kotBackup',id:1,status:'saved'});equal(listeners.size,1);
        emit({kind:'kotBackup',id:2,status:'unauthorized'});equal(await second,'unauthorized');equal(listeners.size,0);equal(timers.size,0);passed++;
        for(const id of [true,'9',0,-1,1.5,Number.MAX_SAFE_INTEGER+1]){await rejects(()=>t.exportBackup(id));passed++}
        equal(calls.length,3);
        const third=t.exportBackup(9),expired=[...timers.values()][0];
        expired();equal(await third,'failed');equal(calls.at(-1),{kind:'cancel',id:3});equal(listeners.size,0);equal(timers.size,0);passed++;
        const fourth=t.exportBackup(9);expired();emit({kind:'kotBackup',id:3,status:'saved'});equal(listeners.size,1);
        emit({kind:'kotBackup',id:4,status:'saved'});equal(await fourth,'saved');equal(timers.size,0);passed++;
        const fifth=t.exportBackup(9);emit({kind:'kotBackup',id:5,status:'invalid'});equal(await fifth,'failed');passed++;
        const newWindow={...window,crypto:{getRandomValues:words=>{words.fill(123);return words}}};
        const other=factory(newWindow,setTimer,clearTimer),fresh=other.exportBackup(9);
        const freshId=calls.at(-1).id;ok(freshId>4095&&Number.isSafeInteger(freshId));
        emit({kind:'kotBackup',id:1,status:'saved'});equal(listeners.size,1);
        emit({kind:'kotBackup',id:freshId,status:'saved'});equal(await fresh,'saved');equal(timers.size,0);passed++;
        bridge.postMessage=()=>{throw Error('closed')};await rejects(()=>t.exportBackup(9));equal(listeners.size,0);equal(timers.size,0);passed++;
    }
    await rejects(()=>factory({__kotWindowsBackup:true,fetch:()=>{}}).exportBackup(7));passed++;
    await rejects(()=>factory({fetch:()=>{}}).exportBackup(7));passed++;
    return passed;
}
module.exports=run;
if(require.main===module){
    const fs=require('node:fs'),path=require('node:path');
    const read=p=>fs.readFileSync(path.join(__dirname,'..','kidontrack/static',p),'utf8');
    run(read('app.js'),read('native-transport.js')).then(n=>console.log(n+' direct backup UI/bridge contracts passed')).catch(e=>{console.error(e);process.exitCode=1;});
}
