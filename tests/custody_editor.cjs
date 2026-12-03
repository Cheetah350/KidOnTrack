'use strict';
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const source=fs.readFileSync(require('node:path').join(__dirname,'../kidontrack/static/extended.js'),'utf8');
const first=source.indexOf('function readCustodyEdit('),last=source.indexOf('async function editCustodyRule(',first);
assert.ok(first>=0&&last>first);
let suppliedChild;
const context={readSpan:(form,id)=>{suppliedChild=id;return {child_id:id,start_time:form.start_time,end_time:form.end_time,repeat:{start:'2026-12-04'}}},
    s:(form,key)=>String(form[key]??''),F:x=>x};
const read=vm.runInNewContext(source.slice(first,last)+'\nreadCustodyEdit',context);
const original={child_id:7,home_id:11,start_time:'08:15:43',end_time:'10:30:12.500',priority:10,start_anchor:'fixed',end_anchor:'fixed',start_offset:0,end_offset:0};
const form={home_id:'12',priority:'20',start_time:'08:15',end_time:'11:15',start_anchor:'first_class',end_anchor:'fixed',start_offset:'-20',end_offset:'5'};
const result=read(form,original);
assert.equal(suppliedChild,7);assert.equal(result.child_id,7);assert.equal(result.home_id,12);
assert.equal(result.start_time,'08:15:43');assert.equal(result.end_time,'11:15');
assert.equal(result.priority,20);assert.equal(result.start_offset,-20);assert.equal(result.end_offset,5);
assert.equal(original.home_id,11);
for(const home_id of ['',0,'-1','1.5','NaN'])assert.throws(()=>read({...form,home_id},original));
console.log('Structured custody editor: 14 assertions PASS');
