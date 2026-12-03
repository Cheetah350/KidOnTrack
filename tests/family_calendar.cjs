'use strict';
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const text=fs.readFileSync(require('node:path').join(__dirname,'../kidontrack/static/extended.js'),'utf8');
const first=text.indexOf('function familyCalendarRows('),last=text.indexOf('function packingProgressMarkup(',first);
assert.ok(first>=0&&last>first);
const {familyCalendarRows,familyCalendarHome,familyCalendarHomes,familyCalendarFilter,familyCalendarRange,familyCalendarDays,familyCalendarMonthOffset,familyCalendarTransport,familyTransportOverlaps,packingProgress}=vm.runInNewContext(text.slice(first,last)+'\n({familyCalendarRows,familyCalendarHome,familyCalendarHomes,familyCalendarFilter,familyCalendarRange,familyCalendarDays,familyCalendarMonthOffset,familyCalendarTransport,familyTransportOverlaps,packingProgress})');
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
assert.equal(familyCalendarRange('2024-02-20',31).first,'2024-02-01');
assert.equal(familyCalendarRange('2024-02-20',31).last,'2024-02-29');
assert.equal(familyCalendarRange('2026-12-30',7).last,'2027-01-05');
assert.equal(familyCalendarRange('2026-12-03',1).last,'2026-12-03');
assert.throws(()=>familyCalendarRange('2026-02-30',31));
assert.equal(familyCalendarMonthOffset('2026-12-01','fr-BE'),1);
const fixture=(start,end)=>({start:Date.parse(start),end:Date.parse(end)});
const spans=[fixture('2026-03-28T22:00:00Z','2026-03-29T22:00:00Z'),
    fixture('2026-03-29T22:00:00Z','2026-03-30T00:00:00Z'),
    fixture('2026-03-27T23:00:00Z','2026-04-01T00:00:00Z')];
const days=familyCalendarDays(spans,'2026-03-28','2026-03-30','Europe/Brussels');
assert.equal(JSON.stringify(days.map(x=>x.rows.length)),'[2,2,2]');
assert.equal(days[1].rows.includes(spans[0]),true);
assert.equal(days[2].rows.includes(spans[0]),false); // exclusive midnight after DST
assert.equal(familyCalendarDays([fixture('2026-10-25T00:30:00Z','2026-10-25T01:30:00Z')],'2026-10-25','2026-10-25','Europe/Brussels')[0].rows.length,1);
assert.equal(familyCalendarDays([fixture('2026-12-03T23:30:00Z','2026-12-04T00:30:00Z')],'2026-12-04','2026-12-04','Asia/Tokyo')[0].rows.length,1);
assert.equal(familyCalendarDays([],'2026-12-01','2026-12-31','Europe/Brussels').length,31);
assert.throws(()=>familyCalendarDays([],'2026-12-01','2027-01-01','Europe/Brussels'));

const homeFixture=(id,kind,home)=>({id,day:'2026-12-03',kind,start:'2026-12-03T08:00:00Z',end:'2026-12-03T09:00:00Z',start_home:home});
const homeRows=familyCalendarRows([
    {child_id:1,name:'A',conflicts:[['1:2026-12-03','2:2026-12-03']],events:[
        homeFixture(1,'activity',{status:'assigned',home_id:11,name:'Home'}),
        homeFixture(2,'school',{status:'conflict',home_id:null}),
        homeFixture(3,'activity',{status:'unassigned',home_id:null}),
        homeFixture(4,'activity',undefined)]},
    {child_id:2,name:'B',events:[homeFixture(5,'activity',{status:'assigned',home_id:12,name:'Home'})]}
]);
const homeChoices=familyCalendarHomes(homeRows);
assert.equal(JSON.stringify(homeChoices.map(x=>x.key)),JSON.stringify(['home:1:11','conflict','unassigned','home:2:12']));
assert.equal(homeChoices[0].childName,'A');
assert.equal(homeChoices[3].childName,'B');
const kinds=new Set(['activity','school']);
assert.equal(familyCalendarFilter(homeRows,kinds).length,5);
const one=familyCalendarFilter(homeRows,kinds,'home:1:11');
assert.equal(one.length,1);
assert.equal(one[0].event.id,1);
assert.equal(one[0].simultaneous,true); // sibling hidden by home filter
assert.equal(one[0].conflict,true); // school event hidden by home filter
assert.equal(familyCalendarFilter(homeRows,kinds,'home:2:12')[0].event.id,5);
assert.equal(familyCalendarFilter(homeRows,kinds,'conflict')[0].event.id,2);
assert.equal(familyCalendarFilter(homeRows,kinds,'unassigned')[0].event.id,3);
assert.equal(familyCalendarFilter(homeRows,new Set(['activity']),'conflict').length,0);
assert.equal(familyCalendarFilter(homeRows,new Set(),'').length,0);
assert.equal(familyCalendarHome(homeRows.find(x=>x.event.id===4)),null);
assert.equal(familyCalendarFilter(homeRows,kinds,'not-a-home').length,0);
console.log('Family calendar, household filter and packing progress contracts: '+count+' overlap comparisons PASS');

const transport=familyCalendarTransport({start:'2026-12-03T08:00:00Z',departure:'2026-12-03T07:40:00Z',preparation:'2026-12-03T07:30:00Z',driver:'Driver',pickup:'Pickup',pickup_minutes:25});
assert.equal(JSON.stringify(transport.map(x=>x.label)),JSON.stringify(['prep_label','departure','driver','pickup','pickup_minutes']));
assert.equal(transport[0].at,'2026-12-03T07:30:00Z');assert.equal(transport[4].minutes,25);
assert.equal(familyCalendarTransport({start:'2026-12-03T08:00:00Z',departure:'invalid',driver:' ',pickup_minutes:1441}).length,0);
assert.equal(familyCalendarTransport({start:'2026-12-03T08:00:00Z',departure:'2026-12-03T08:00:00Z',preparation:'2026-12-03T08:00:00Z'}).length,0);
assert.equal(familyCalendarTransport({start:'2026-12-03T08:00:00Z',departure:'2026-12-03T07:30:00Z',preparation:'2026-12-03T08:00:00Z'})[0].label,'departure');
console.log('Family calendar transport display contracts: PASS');

const reservations=(seed)=>{
    const rows=[];
    for(let i=0;i<60;i++){
        const start=Date.UTC(2026,11,3,8)+(seed*17+i*31)%120*60000,end=start+(1+(i*7+seed)%30)*60000;
        const e={kind:i%13===0?'holiday':'activity',driver_id:1+i%3,pickup_id:1+(i+seed)%3,pickup_minutes:i%9,
            departure:new Date(start-(i%17)*60000).toISOString()};
        rows.push({event:e,start,end});
    }
    return rows;
};
for(let seed=0;seed<30;seed++){
    const rows=reservations(seed);
    const intervals=row=>row.event.kind==='holiday'?[]:[
        [row.event.driver_id,Date.parse(row.event.departure),row.start],
        [row.event.pickup_id,row.end,row.end+row.event.pickup_minutes*60000]
    ].filter(x=>x[1]<x[2]);
    familyTransportOverlaps(rows);
    for(const row of rows)assert.equal(row.transportOverlap,rows.some(other=>other!==row&&intervals(row).some(a=>intervals(other).some(b=>a[0]===b[0]&&a[1]<b[2]&&b[1]<a[2]))));
}
console.log('Account-bound transport overlap oracle: PASS');

const trip=(childId,code='ride',minutes=20,driver=1)=>{
    const start=Date.parse('2026-12-03T08:00:00Z');
    return {childId,start,end:start+3600000,event:{kind:'activity',driver_id:driver,
        departure:new Date(start-minutes*60000).toISOString(),driver_trip:code}};
};
let sharedRows=[trip(1),trip(2)];
familyTransportOverlaps(sharedRows);
assert.ok(sharedRows.every(r=>r.sharedTransport&&!r.transportOverlap));
sharedRows.push(trip(3,'different'));
familyTransportOverlaps(sharedRows);
assert.ok(sharedRows.every(r=>r.transportOverlap));
assert.ok(!sharedRows[2].sharedTransport);
sharedRows=[trip(1),trip(2,'ride',21)];familyTransportOverlaps(sharedRows);
assert.ok(sharedRows.every(r=>!r.sharedTransport&&r.transportOverlap));
sharedRows=[trip(1),trip(1)];familyTransportOverlaps(sharedRows);
assert.ok(sharedRows.every(r=>!r.sharedTransport&&r.transportOverlap));
sharedRows=[trip(1),trip(2,'ride',20,2)];familyTransportOverlaps(sharedRows);
assert.ok(sharedRows.every(r=>!r.sharedTransport&&!r.transportOverlap));
sharedRows=[trip(1,''),trip(2,'')];familyTransportOverlaps(sharedRows);
assert.ok(sharedRows.every(r=>!r.sharedTransport&&r.transportOverlap));
console.log('Explicit shared trip contracts: PASS');
