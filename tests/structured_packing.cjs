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
