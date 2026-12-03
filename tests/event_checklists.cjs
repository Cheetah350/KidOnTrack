'use strict';
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const text=fs.readFileSync(require('node:path').join(__dirname,'../kidontrack/static/extended.js'),'utf8');
const start=text.indexOf('function transferClock('),end=text.indexOf('async function applyTransferModel(',start);
assert.ok(start>=0&&end>start);
const {selectedEventOccurrences,eventOccurrenceKey,eventChecklistTitle}=vm.runInNewContext(text.slice(start,end)+'\n({selectedEventOccurrences,eventOccurrenceKey,eventChecklistTitle})',{F:k=>k,language:'en-GB'});
const form=keys=>({has:key=>keys.includes(key)});
const a={event_id:1,day:'2026-12-04'},b={event_id:1,day:'2026-12-11'},c={event_id:2,day:'2026-12-04'};
assert.equal(eventOccurrenceKey(a),'event-1:2026-12-04');
assert.equal(JSON.stringify(selectedEventOccurrences([a,b,c],form([eventOccurrenceKey(a),eventOccurrenceKey(b)]))),JSON.stringify([a,b]));
assert.equal(JSON.stringify(selectedEventOccurrences([a,b,c],form([eventOccurrenceKey(c)]))),JSON.stringify([c]));
assert.throws(()=>selectedEventOccurrences([a],form([])));
for(const id of [0,-1,'2',1.5,Number.MAX_SAFE_INTEGER+1]){
    assert.throws(()=>eventOccurrenceKey({...a,event_id:id}));
}
for(const day of [null,'2026-02-30','2026-12-4','2026-13-01','1899-12-31','2201-01-01','2026-12-04T00:00:00Z']){
    assert.throws(()=>eventOccurrenceKey({...a,day}));
}
assert.throws(()=>selectedEventOccurrences([a,a],form([eventOccurrenceKey(a)])));
const many=Array.from({length:21},(_,i)=>({event_id:i+1,day:'2026-12-04'}));
assert.throws(()=>selectedEventOccurrences(many,form(many.map(eventOccurrenceKey))));
const at='2027-03-28T01:30:00.000000+00:00';
const label=eventChecklistTitle({at,child_name:'Fixture',title:'Trip'},'Europe/Brussels');
assert.ok(label.includes('Fixture · '));
assert.ok(label.includes('03:30'));
assert.ok(label.endsWith('Trip'));
console.log('Event checklist selection and display contracts: PASS');
