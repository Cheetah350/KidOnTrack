'use strict';
// A conservative geometry-based suggestion. It never writes to the calendar.
const TT_DAYS=[
    ['mon','monday','lun','lundi','ma','maandag','mo','montag'],
    ['tue','tues','tuesday','mar','mardi','di','dinsdag','dienstag'],
    ['wed','wednesday','mer','mercredi','wo','woensdag','mi','mittwoch'],
    ['thu','thur','thurs','thursday','jeu','jeudi','do','donderdag','donnerstag'],
    ['fri','friday','ven','vendredi','vr','vrijdag','fr','freitag'],
    ['sat','saturday','sam','samedi','za','zaterdag','sa','samstag'],
    ['sun','sunday','dim','dimanche','zo','zondag','so','sonntag']
];
function timetableGrid(tsv){
    const words=String(tsv||'').split(/\r?\n/).slice(1).map(line=>{
        const a=line.split('\t');
        if(a[0]!=='5'||a.length<12)return null;
        const x=Number(a[6]),y=Number(a[7]),w=Number(a[8]),h=Number(a[9]),confidence=Number(a[10]);
        const text=a.slice(11).join(' ').trim();
        if(!text||![x,y,w,h,confidence].every(Number.isFinite)||w<=0||h<=0)return null;
        return {text,x:x+w/2,y:y+h/2,h,w,confidence};
    }).filter(Boolean);
    if(words.length<4||words.length>12000)throw Error('timetable_grid_unreadable');
    const heights=words.map(w=>w.h).sort((a,b)=>a-b),tolerance=Math.max(5,heights[Math.floor(heights.length/2)]*.75);
    const lines=[];
    for(const word of words.sort((a,b)=>a.y-b.y||a.x-b.x)){
        const last=lines.at(-1);
        if(last&&Math.abs(last.y-word.y)<=tolerance){last.words.push(word);last.y=last.words.reduce((s,w)=>s+w.y,0)/last.words.length;}
        else lines.push({y:word.y,words:[word]});
    }
    function dayIndex(w){return TT_DAYS.findIndex(a=>a.includes(w.text.toLowerCase().replace(/[.:]$/,'')))}
    const header=lines.map(line=>({line,days:line.words.map(w=>({...w,day:dayIndex(w)})).filter(w=>w.day>=0).sort((a,b)=>a.x-b.x)}))
        .filter(x=>x.days.length>=2&&new Set(x.days.map(w=>w.day)).size===x.days.length)
        .sort((a,b)=>b.days.length-a.days.length||a.line.y-b.line.y)[0];
    if(!header)throw Error('timetable_grid_unreadable');
    const cols=header.days;
    const minGap=Math.min(...cols.slice(1).map((w,i)=>w.x-cols[i].x));
    if(minGap<20)throw Error('timetable_grid_unreadable');
    const left=cols[0].x-minGap*.5;
    const rowAnchors=[];
    const regex=/\b(\d{1,2})[:hH.](\d{2})\b/g;
    for(const line of lines.filter(l=>l.y>header.line.y+tolerance)){
        const label=line.words.filter(w=>w.x<left).sort((a,b)=>a.x-b.x).map(w=>w.text).join(' ');
        const times=[...label.matchAll(regex)].map(m=>Number(m[1])*60+Number(m[2]));
        if(times.length===2&&times[0]>=0&&times[1]<1440&&times[0]<times[1]){
            rowAnchors.push({y:line.y,start:times[0],end:times[1],cells:cols.map(()=>[])});
        }
    }
    if(!rowAnchors.length||rowAnchors.length>60)throw Error('timetable_grid_unreadable');
    const typicalGap=rowAnchors.length>1?Math.min(...rowAnchors.slice(1).map((r,i)=>r.y-rowAnchors[i].y)):tolerance*4;
    for(const w of words){
        if(w.y<=header.line.y+tolerance||w.x<left)continue;
        let row=rowAnchors.reduce((best,r)=>Math.abs(r.y-w.y)<Math.abs(best.y-w.y)?r:best,rowAnchors[0]);
        if(Math.abs(row.y-w.y)>Math.max(tolerance,typicalGap*.52))continue;
        const idx=cols.reduce((best,c,i)=>Math.abs(c.x-w.x)<Math.abs(cols[best].x-w.x)?i:best,0);
        if(Math.abs(cols[idx].x-w.x)>minGap*.58)continue;
        row.cells[idx].push(w);
    }
    const timeLabel=n=>String(Math.floor(n/60)).padStart(2,'0')+':'+String(n%60).padStart(2,'0');
    const names=['mon','tue','wed','thu','fri','sat','sun'];
    const table=[['start','end',...cols.map(c=>names[c.day])].join('\t')];
    for(const r of rowAnchors){
        table.push([timeLabel(r.start),timeLabel(r.end),...r.cells.map(c=>c.sort((a,b)=>a.y-b.y||a.x-b.x).map(w=>w.text).join(' '))].join('\t'));
    }
    if(!rowAnchors.some(r=>r.cells.some(c=>c.length)))throw Error('timetable_grid_unreadable');
    return table.join('\n');
}
if(typeof module!=='undefined')module.exports={timetableGrid};
