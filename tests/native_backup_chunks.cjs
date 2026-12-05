'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs');
const source=fs.readFileSync(process.argv[2]||require('node:path').join(__dirname,'../kidontrack/static/app.js'),'utf8');
const start=source.indexOf('async function nativeBackup('),end=source.indexOf('\n}',start)+2;
assert(start>=0&&end>start);
const fragment=source.slice(start,end),CHUNK=1048576,token='a'.repeat(43),size=17*CHUNK+3;
function make({badSize=false,badChunk=false,staleAt=0,short=false}={}){
    const calls=[];let epoch=0;
    const current=()=>{if(epoch)throw Error('stale')};
    const tr=x=>x;
    const fetch=async(path,options)=>{
        calls.push([path,options]);
        if(path.endsWith('/start'))return {ok:true,redirected:false,json:async()=>({ticket:token,size:badSize?65*CHUNK:size,chunk_size:CHUNK})};
        if(options.method==='DELETE')return {ok:true};
        const off=Number(path.split('/').pop());
        if(staleAt===off&&off>0)epoch++;
        const length=Math.min(CHUNK,size-off)-(short?1:0);
        return {ok:true,redirected:false,headers:{get:()=>badChunk?'text/html':'application/octet-stream'},arrayBuffer:async()=>new Uint8Array(length).fill(off/CHUNK).buffer};
    };
    return {nativeBackup:new Function('fetch','tr',fragment+'\nreturn nativeBackup;')(fetch,tr),current,calls};
}
(async()=>{
    const good=make(),blob=await good.nativeBackup(good.current),bytes=new Uint8Array(await blob.arrayBuffer());
    assert.equal(blob.size,size);for(let i=0;i<bytes.length;i++)assert.equal(bytes[i],Math.floor(i/CHUNK));
    assert.equal(good.calls.length,20);assert.equal(good.calls.at(-1)[1].method,'DELETE');
    for(const mode of ['badSize','badChunk','short']){const x=make({[mode]:true});await assert.rejects(x.nativeBackup(x.current));assert.equal(x.calls.at(-1)[1].method,'DELETE');}
    const stale=make({staleAt:CHUNK});await assert.rejects(stale.nativeBackup(stale.current),/stale/);assert.equal(stale.calls.length,3);assert.notEqual(stale.calls.at(-1)[1].method,'DELETE');
    console.log('5 native backup chunk scenarios PASS (17 MiB + 3 bytes exact reconstruction)');
})().catch(error=>{console.error(error);process.exitCode=1});
