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
