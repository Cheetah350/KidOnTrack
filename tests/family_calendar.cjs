'use strict';
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const text=fs.readFileSync(require('node:path').join(__dirname,'../kidontrack/static/extended.js'),'utf8');
const first=text.indexOf('function familyCalendarRows('),last=text.indexOf('function packingProgressMarkup(',first);
assert.ok(first>=0&&last>first);
const {familyCalendarRows,packingProgress}=vm.runInNewContext(text.slice(first,last)+'\n({familyCalendarRows,packingProgress})');
let count=0;
for(let seed=0;seed<100;seed++){
    const families=Array.from({length:5},(_,i)=>({child_id:i+1,name:'Fixture',conflicts:[],
        events:Array.from({length:12},(_,j)=>{
            const s=(seed*17+i*31+j*19)%120;
            return {id:i*100+j,day:'2026-12-03',kind:j%11===0?'holiday':'activity',
                start:new Date(1764806400000+s*60000).toISOString(),
                end:new Date(1764806400000+(s+1+(seed+j*7)%30)*60000).toISOString()};
        })}));
    const rows=familyCalendarRows(families);
    for(const row of rows){
        const expected=row.event.kind!=='holiday'&&rows.some(x=>x.event.kind!=='holiday'&&x.childId!==row.childId&&x.start<row.end&&x.end>row.start);
        assert.equal(row.simultaneous,expected);count++;
    }
    assert.ok(familyCalendarRows(families,'1').every(x=>x.childId===1&&!x.simultaneous));
    const subset=familyCalendarRows(families,[1,3]);
    assert.equal(subset.length,24);
    for(const row of subset){
        assert.ok([1,3].includes(row.childId));
        assert.equal(row.simultaneous,row.event.kind!=='holiday'&&subset.some(x=>x.event.kind!=='holiday'&&x.childId!==row.childId&&x.start<row.end&&x.end>row.start));
    }
    assert.equal(familyCalendarRows(families,[]).length,0);
}
assert.equal(packingProgress([{checked:true},{checked:false},{checked:true}]).done,2);
assert.equal(packingProgress([]).total,0);
console.log('Family calendar and packing progress contracts: '+count+' overlap comparisons PASS');
