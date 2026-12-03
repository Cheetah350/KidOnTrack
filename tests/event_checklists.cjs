'use strict';
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const text=fs.readFileSync(require('node:path').join(__dirname,'../kidontrack/static/extended.js'),'utf8');
const start=text.indexOf('function transferClock('),end=text.indexOf('async function applyTransferModel(',start);
assert.ok(start>=0&&end>start);
const {selectedEventIds,eventChecklistTitle}=vm.runInNewContext(text.slice(start,end)+'\n({selectedEventIds,eventChecklistTitle})',{F:k=>k,language:'en-GB'});
const form=keys=>({has:key=>keys.includes(key)});
assert.equal(JSON.stringify(selectedEventIds([{event_id:1},{event_id:2}],form(['event-2']))),JSON.stringify([2]));
assert.throws(()=>selectedEventIds([{event_id:1}],form([])));
for(const id of [0,-1,'2',1.5,Number.MAX_SAFE_INTEGER+1]){
    assert.throws(()=>selectedEventIds([{event_id:id}],form(['event-'+id])));
}
assert.throws(()=>selectedEventIds([{event_id:1},{event_id:1}],form(['event-1'])));
const many=Array.from({length:21},(_,i)=>({event_id:i+1}));
assert.throws(()=>selectedEventIds(many,form(many.map(x=>'event-'+x.event_id))));
const at='2027-03-28T01:30:00.000000+00:00';
const label=eventChecklistTitle({at,child_name:'Fixture',title:'Trip'},'Europe/Brussels');
assert.ok(label.includes('Fixture · '));
assert.ok(label.includes('03:30'));
assert.ok(label.endsWith('Trip'));
console.log('Event checklist selection and display contracts: PASS');
