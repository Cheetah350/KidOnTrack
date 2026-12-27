'use strict';
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const text=fs.readFileSync(require('node:path').join(__dirname,'../kidontrack/static/extended.js'),'utf8');
const start=text.indexOf('function structuredPackingLines('),end=text.indexOf('async function renderStructuredPacking(',start);
assert.ok(start>=0&&end>start);
const parse=vm.runInNewContext(text.slice(start,end)+'\nstructuredPackingLines',{F:k=>k});
const a={id:1,name:'Bottle',revision:2,archived:false},b={id:2,name:'Bottle',revision:3,archived:false};
const form=values=>({get:key=>values[key]??null});
const selected=new Map([[2,b],[1,a]]);
assert.equal(JSON.stringify(parse(selected,form({'structured-qty-1':'2','structured-qty-2':'999'}))),
    JSON.stringify([{material_id:2,material_revision:3,quantity:999},{material_id:1,material_revision:2,quantity:2}]));
for(const raw of ['0','01','1000','-1','1.5','2e1',' 1','1 ',null,2]){
    assert.throws(()=>parse(new Map([[1,a]]),form({'structured-qty-1':raw})));
}
assert.throws(()=>parse(new Map([[1,null]]),form({'structured-qty-1':'1'})));
assert.throws(()=>parse(new Map([[1,{...a,archived:true}]]),form({'structured-qty-1':'1'})));
assert.throws(()=>parse(new Map(),form({})));
assert.throws(()=>parse(new Map(Array.from({length:81},(_,i)=>[i+1,a])),form({})));
console.log('Structured packing form contracts: PASS');

const first=text.indexOf('function structuredArchivePage('),last=text.indexOf('function attachStructuredArchive(',first);
assert.ok(first>=0&&last>first);
const archive=vm.runInNewContext(text.slice(first,last)+'\nstructuredArchivePage',{F:k=>k});
const item=id=>({id,revision:2,name:'Fixture',archived:true});
const page={items:Array.from({length:20},(_,i)=>item(i+1)),after_id:20};
assert.equal(archive(page),page);
assert.equal(archive({items:[item(21)],after_id:null},20).items.length,1);
assert.equal(archive({items:[],after_id:null},20).items.length,0);
for(const value of [
    {...page,after_id:19},{...page,after_id:'20'},{...page,items:[]},
    {...page,items:[...page.items,item(21)]},{items:[item(21),item(21)],after_id:null},
    {items:[item(20)],after_id:null},{items:[{...item(21),archived:false}],after_id:null},
    {items:[{...item(21),revision:0}],after_id:null}
])assert.throws(()=>archive(value,20));
console.log('Structured archive paging contracts: PASS');

// Exercise actual Tomorrow request/action lifetime with deferred network and DOM adapters.
async function testTomorrowLifetime(make,assert){
    const owner={id:1,role:'parent'},other={id:99,role:'parent'};
    function fixture(){
        const box={dataset:{tom:'0'},checked:true,disabled:false},progress={},event={},transfer={};
        const el={isConnected:true,innerHTML:'initial',contains:x=>x===box,
            querySelectorAll:()=>[box],querySelector:s=>({'#tomorrow-progress':progress,'#event-checklists-view':event,'#transfer-checklists-view':transfer})[s]};
        const lists=[],writes=[],toasts=[];
        let resolve;
        const ctx={me:owner,extChild:2,extViewEpoch:1,extSection:'tomorrow',today:'old',language:'nl',
            fam:()=>new Promise(r=>resolve=r),dayPlus:()=> '2026-12-03',F:x=>x,esc:String,packingProgressMarkup:()=> 'progress',
            renderTransferLists:async(node,child,parent,mode,live)=>lists.push([node,child,parent,mode,live()]),
            planApi:async(...args)=>writes.push(args),toast:x=>toasts.push(x),render:async()=>{}};
        const api=make(ctx);
        const data={day:'2026-12-04',items:[{name:'Bottle',checked:false,events:[{event:12,day:'2026-12-04',title:'Source title',text_variants:{nl:'Vertaling'}},{event:13,day:'2026-12-04',title:'Other source'}]}]};
        return {ctx,api,el,box,lists,writes,toasts,data,finish:()=>resolve(data)};
    }
    for(const invalidate of [
        f=>f.ctx.extChild=3,f=>f.ctx.extViewEpoch=2,f=>f.ctx.me=other,
        f=>f.ctx.extSection='notes',f=>f.el.isConnected=false
    ]){
        const f=fixture(),pending=f.api.renderTomorrow(f.el,2,true,owner,1);
        invalidate(f);f.finish();await pending;
        assert.equal(f.el.innerHTML,'initial');assert.equal(f.ctx.today,'old');assert.equal(f.lists.length,0);
    }
    const f=fixture(),pending=f.api.renderTomorrow(f.el,2,true,owner,1);
    f.finish();await pending;
    assert.equal(f.ctx.today,'2026-12-03');assert.equal(f.lists.length,2);
    assert.equal(f.el.innerHTML.includes('Vertaling · Other source'),true);
    assert.equal(f.el.innerHTML.includes('vrijdag 4 december 2026'),true);
    assert.deepEqual(f.lists.map(x=>x.slice(1)),[[2,true,true,true],[2,true,false,true]]);
    f.ctx.extViewEpoch=2;await f.box.onchange();assert.equal(f.writes.length,0);
    f.ctx.extViewEpoch=1;
    let release;f.ctx.planApi=(...args)=>{f.writes.push(args);return new Promise(r=>release=r)};
    const action=f.box.onchange();assert.equal(f.writes.length,1);assert.equal(f.box.disabled,true);
    await f.box.onchange();assert.equal(f.writes.length,1);
    f.ctx.me=other;release();await action;
    assert.equal(f.writes.length,1);assert.equal(f.toasts.length,0);assert.equal(f.box.disabled,false);
    const g=fixture(),p=g.api.renderTomorrow(g.el,2,true,owner,1);g.finish();await p;
    await g.box.onchange();assert.equal(g.writes.length,2);assert.equal(g.toasts.length,1);
    const h=fixture();h.ctx.renderTransferLists=async()=>{h.ctx.extChild=3;h.lists.push('first')};
    const q=h.api.renderTomorrow(h.el,2,true,owner,1);h.finish();await q;assert.equal(h.lists.length,1);
}
const tomorrowStart=text.indexOf('function tomorrowViewCurrent('),tomorrowEnd=text.indexOf('async function extendedView(){',tomorrowStart);
assert.ok(tomorrowStart>=0&&tomorrowEnd>tomorrowStart);
const appLines=fs.readFileSync(require('path').join(__dirname,'../kidontrack/static/app.js'),'utf8').split('\n');
const freeText=appLines.find(line=>line.startsWith('const freeTextLabel='));
const fmt=appLines.find(line=>line.startsWith('const fmt='));
assert.ok(freeText&&fmt);
testTomorrowLifetime(ctx=>vm.runInNewContext(fmt+'\n'+freeText+'\n'+text.slice(tomorrowStart,tomorrowEnd)+'\n({renderTomorrow,tomorrowViewCurrent})',ctx),{equal:assert.equal,deepEqual:(a,b)=>assert.equal(JSON.stringify(a),JSON.stringify(b))}).then(()=>console.log('Tomorrow view lifetime contracts: PASS')).catch(error=>{console.error(error);process.exitCode=1;});
