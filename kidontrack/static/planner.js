'use strict';
let planChild=null, planHomeFilter=null, planFirst='', planLast='', planHomes=[], planSeries=[], planRules=[];
const P = k=>tr(k);
const planApi=(p,m='GET',b)=>api('/planner'+p,m,b);
const dayPlus=(d,n)=>{let x=new Date(d+'T12:00:00Z');x.setUTCDate(x.getUTCDate()+n);return x.toISOString().slice(0,10)};
const planKinds=['school','activity','appointment','homework','exam','holiday','public_holiday','camp','trip','stage','personal'];
const planFreq=['once','daily','weekly','monthly','yearly'];
const planClock=x=>new Intl.DateTimeFormat(language,{hour:'2-digit',minute:'2-digit',day:'numeric',month:'short',year:'numeric'}).format(new Date(x));
function planInput(n,v,type='text',extra=''){return field(n,P(n),input(n,v,type,extra));}
function planSelect(n,values,v){return field(n,P(n),select(n,values.map(x=>Array.isArray(x)?x:[x,P(x==='material'?'supplies':x)]),v));}
function reminderMinutes(values=[]){
    return '<fieldset class="full"><legend>'+esc(P('new_rule')+' · '+P('prep_label'))+'</legend>'+
        '<div class="reminders">'+(values.length?values:['']).map(value=>
            '<label>'+esc(P('minutes'))+input('reminder_minutes',value,'number','min="0" max="10080"').replace('id="f-reminder_minutes"','')+'</label>').join('')+
        '</div><button type="button" class="secondary" id="more-minutes" aria-label="'+esc(P('new_rule'))+'">+</button></fieldset>';
}
function readMinutes(form){
    return form.getAll('reminder_minutes').filter(value=>value!=='').map(Number);
}
function repeatFields(r){
    return planInput('start',r.start,'date','required')+
        planSelect('frequency',planFreq,r.frequency)+
        '<div class="full repeat-more">'+
        field('weekdays',P('weekdays'),'<div class="checks">'+weekday.map((w,i)=>check('w'+i,w,(r.weekdays||[]).includes(i))).join('')+'</div>',true)+
        planSelect('ordinal',[['',P('none')],...[-1,1,2,3,4,5].map(x=>[x,x===-1?P('last'):String(x)])],r.ordinal??'')+
        planInput('interval',r.interval??1,'number','min="1" max="366" required')+
        planInput('until',r.until||'','date')+
        '<details class="full" '+(r.count||r.excluded?.length?'open':'')+'><summary>'+esc(P('Paramètres'))+'</summary>'+
        planInput('repeat_count',r.count??'','number','min="1" max="1000"')+
        '<div class="field"><label for="skip-date">'+esc(P('excluded'))+'</label><div class="row">'+
        '<input type="date" id="skip-date"><button type="button" class="secondary" id="skip-add" aria-label="'+esc(P('excluded'))+'">+</button></div>'+
        '<div id="skip-list" class="actions"></div>'+input('excluded',(r.excluded||[]).join(','),'hidden')+'</div></details></div>';
}
function planRepeat(b){
    const r=b.repeat||{start:planFirst||today,frequency:'once'};
    return repeatFields(r)+
        field('finish',P('end'),input('finish',dayPlus(r.start,b.end_day_offset??0),'date','required'))+
        input('end_day_offset',b.end_day_offset??0,'hidden')+
        '<div class="stay-times full">'+planInput('start_time',(b.start_time||'08:00').slice(0,5),'time','required')+
        planInput('end_time',(b.end_time||'09:00').slice(0,5),'time','required')+'</div>'+
        planInput('timezone',b.timezone||SetupGuide.zone(),'text','required maxlength="64"');
}
function bindRepeat(form){
    const extra=form.querySelector('.repeat-more');
    if(!extra)return;
    const {start,finish,frequency,until,ordinal,interval,excluded,end_day_offset}=form.elements;
    const days=extra.querySelector('.checks');
    const custom=form.elements.namedItem('custom_repeat');
    const chosenStart=()=>new Date(start.value+'T12:00:00Z').getUTCDay();
    let autoDay=!days.querySelector(':checked');
    days.onchange=()=>{autoDay=false;};
    const unit={daily:'calendar_day',weekly:'calendar_week',monthly:'calendar_month',yearly:'calendar_year'};
    function adapt(){
        const mode=frequency.value,monthly=mode==='monthly';
        extra.hidden=mode==='once'||custom&&!custom.checked;
        extra.querySelectorAll('input,select').forEach(x=>x.disabled=extra.hidden);
        ordinal.parentElement.hidden=!monthly;
        days.parentElement.hidden=mode!=='weekly'&&!(monthly&&ordinal.value);
        if(!days.parentElement.hidden&&autoDay&&start.value){
            days.querySelectorAll('input').forEach((box,i)=>box.checked=i===(chosenStart()+6)%7);
        }
        if(unit[mode])interval.labels[0].textContent=P('interval')+' · '+P(unit[mode]);
        if(custom)start.parentElement.hidden=frequency.parentElement.hidden=start.disabled=frequency.disabled=!custom.checked;
    }
    function syncDates(){
        until.min=start.value;adapt();
        if(!finish)return;
        finish.min=start.value;
        if(!start.value||!start.validity.valid)return;
        finish.max=dayPlus(start.value,366);
        finish.value=dayPlus(start.value,Number(end_day_offset.value));
    }
    if(finish)finish.oninput=()=>{
        if(finish.validity.valid&&start.value)end_day_offset.value=(finish.valueAsNumber-start.valueAsNumber)/86400000;
    };
    start.addEventListener('change',syncDates);
    if(finish)form.addEventListener('submit',()=>{
        if(finish.validity.valid&&start.value)end_day_offset.value=(finish.valueAsNumber-start.valueAsNumber)/86400000;
    });
    const skip=form.querySelector('#skip-date'),list=form.querySelector('#skip-list');
    const dates=new Set(excluded.value.split(',').filter(Boolean));
    function paint(){
        list.replaceChildren();excluded.value=[...dates].join(',');
        for(const day of dates){
            const b=document.createElement('button');
            b.type='button';b.className='secondary';b.textContent=fmt(day)+' ×';
            b.onclick=()=>{dates.delete(day);paint();};list.append(b);
        }
    }
    form.querySelector('#skip-add').onclick=()=>{if(skip.value){dates.add(skip.value);skip.value='';paint();}};
    if(custom)custom.onchange=adapt;
    frequency.onchange=ordinal.onchange=adapt;
    syncDates();adapt();paint();
}
function readRepeat(f){
    const frequency=s(f,'frequency'),once=frequency==='once';
    const ordinal=frequency==='monthly'&&s(f,'ordinal')?Number(f.get('ordinal')):null;
    return {start:s(f,'start'),until:once?null:nullable(f,'until'),frequency,interval:once?1:Number(f.get('interval')),
        count:nullable(f,'repeat_count')===null?null:Number(f.get('repeat_count')),
        weekdays:frequency==='weekly'||ordinal?weekday.map((_,i)=>i).filter(i=>on(f,'w'+i)):[],
        ordinal,excluded:s(f,'excluded').split(',').filter(Boolean)};
}
function readSpan(f,childId=planChild){
    return {repeat:readRepeat(f),start_time:s(f,'start_time'),end_time:s(f,'end_time'),
        end_day_offset:Number(f.get('end_day_offset')),timezone:s(f,'timezone'),child_id:childId};
}
function mergePackingTemplate(current,items){
    const merged=[...new Set([...current.split(',').map(x=>x.trim()).filter(Boolean),...items])];
    const text=merged.join(', ');
    return merged.length<=80&&text.length<=2000&&merged.every(x=>Array.from(x).length<=100)?text:null;
}
async function attachPackingTemplates(form){
    const slot=form?.querySelector('#packing-template-picker');
    if(!slot||me?.role!=='parent'||me.scoped)return;
    const owner=me.id;
    try{
        const templates=await api('/family/packing-templates');
        if(!Array.isArray(templates)||!templates.length||!modal.open||!form.isConnected||
            document.querySelector('#editor')!==form||me?.id!==owner||me.role!=='parent'||me.scoped)return;
        slot.innerHTML=field('packing_template',P('packing_templates'),
            select('packing_template',[['',P('none')],...templates.map(t=>[t.id,t.name])],''),true)+
            '<button type="button" class="secondary" data-apply-packing disabled>'+esc(P('apply_template'))+'</button>';
        slot.hidden=false;
        const choice=slot.querySelector('select'),button=slot.querySelector('button');
        choice.onchange=()=>{button.disabled=!choice.value};
        button.onclick=()=>{
            const template=templates.find(t=>String(t.id)===choice.value);
            const material=form.querySelector('#f-material');
            if(!template||!material)return;
            const value=mergePackingTemplate(material.value,template.items);
            if(value===null){toast(P('Vérifie les champs du formulaire.'));return;}
            material.value=value;
        };
    }catch(error){
        // An older server may not expose templates. The ordinary editor still works.
        if(error.status!==404&&modal.open&&form.isConnected&&document.querySelector('#editor')===form)toast(error.message);
    }
}

function eventForm(event,{childId,homeId,homes,save,batchChildren=[],parentStays=null}){
    const fixedHome=homeId!=null;
    const homeField=fixedHome?'':planSelect('home_id',[['',P('all_homes')],...homes.map(home=>[home.id,home.name])],event.home_id??'');
    const stayChoices=parentStays&&[...parentStays];
    if(stayChoices&&event.parent_stay_id&&!stayChoices.some(x=>x[0]===event.parent_stay_id))stayChoices.push([event.parent_stay_id,P('parent_stay')+' #'+event.parent_stay_id]);
    const stayField=stayChoices&&stayChoices.length?planSelect('parent_stay',[['',P('none')],...stayChoices],event.parent_stay_id??''):'';
    const others=batchChildren.filter(u=>u.id!==childId);
    const childField=others.length?`<fieldset class="full"><legend>${esc(P('Enfants concernés'))}</legend>
        <div class="checks"><label><input type="checkbox" checked disabled> ${esc(batchChildren.find(u=>u.id===childId)?.name||P('Enfant'))}</label>
        ${others.map(u=>`<label><input type="checkbox" name="batch_child_ids" value="${Number(u.id)}"> ${esc(u.name)}</label>`).join('')}</div>
        <p class="muted small">${esc(P('batch_help'))}</p></fieldset>`:'';
    showForm(P(event.id?'edit_event':'new_event'),
        childField+
        planInput('title',event.title||'','text','required maxlength="120"')+
        planSelect('kind',planKinds,event.kind||'activity')+
        planRepeat(event)+
        '<details class="full activity-settings" '+(event.id||event.preparation||event.travel?'open':'')+'><summary>'+esc(P('event_settings'))+'</summary>'+
        homeField+stayField+planInput('color',event.color||'#4385dc','color')+
        planInput('preparation',event.preparation||0,'number','min="0" max="1440" required')+
        planInput('travel',event.travel||0,'number','min="0" max="1440" required')+
        planInput('material',(event.material||[]).join(', '),'text','maxlength="2000"')+
        (me?.role==='parent'&&!me.scoped?'<div id="packing-template-picker" class="full" hidden></div>':'')+
        reminderMinutes(event.reminder_minutes)+'</details>',
        form=>save({
            ...readSpan(form,childId),title:s(form,'title'),kind:s(form,'kind'),
            home_id:fixedHome?homeId:nullable(form,'home_id')===null?null:Number(form.get('home_id')),
            color:s(form,'color'),preparation:Number(form.get('preparation')),travel:Number(form.get('travel')),
            ...(stayChoices?{parent_stay_id:form.get('parent_stay')?Number(form.get('parent_stay')):null}:{}),
            material:s(form,'material').split(',').map(value=>value.trim()).filter(Boolean),
            reminder_minutes:readMinutes(form)
        },form)
    );
    const editor=document.querySelector('#editor');
    const details=editor.querySelector('details.activity-settings');
    details.querySelector('summary').after(editor.elements.timezone.closest('.field'));
    const shared=()=>{
        const multi=!!editor.querySelector('[name=batch_child_ids]:checked');
        for(const entry of [editor.elements.home_id,editor.elements.parent_stay]){
            if(!entry)continue;
            entry.disabled=multi;entry.parentElement.hidden=multi;
        }
    };
    editor.querySelectorAll('[name=batch_child_ids]').forEach(x=>x.onchange=shared);
    shared();
    void attachPackingTemplates(editor);
}

function editPlanEvent(id){
    const event=planSeries.find(item=>item.id===id)||{};
    const childId=planChild;
    const batchChildren=!id&&me?.role==='parent'&&!me.scoped?users.filter(u=>u.role==='child'&&u.active):[];
    const parentStays=planSeries.filter(x=>x.id!==id&&['camp','trip'].includes(x.kind)&&x.repeat.frequency==='once').map(x=>[x.id,x.title+' · '+x.repeat.start]);
    eventForm(event,{childId,homes:planHomes,batchChildren,parentStays,
        save:(body,form)=>{
            const otherIds=form.getAll('batch_child_ids').map(Number);
            if(!otherIds.length)return planApi('/series'+(id?'/'+id:''),id?'PUT':'POST',body);
            const allowed=new Set(batchChildren.map(u=>u.id));
            const ids=[childId,...otherIds];
            if(body.parent_stay_id!==null)throw new Error(P('stay_link_invalid'));
            if(body.home_id!==null||ids.length>20||new Set(ids).size!==ids.length||ids.some(uid=>!allowed.has(uid)))
                throw new Error(P('batch_help'));
            return planApi('/series/batch','POST',{events:ids.map(uid=>({...body,child_id:uid}))});
        }});
}

const occurrencePath=(id,day)=>'/series/'+Number(id)+'/occurrence/'+encodeURIComponent(day);
function canEditOccurrence(e){
    const civil=new Intl.DateTimeFormat('en-CA',{timeZone:e.timezone||'Europe/Brussels',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(new Date());
    const parts=Object.fromEntries(civil.map(x=>[x.type,x.value]));
    return e.day>=parts.year+'-'+parts.month+'-'+parts.day&&!['holiday','public_holiday'].includes(e.kind);
}
function occurrenceActions(e){
    return me.role==='parent'&&canEditOccurrence(e)?
        `<div class="actions"><button class="secondary" data-occ-edit="${e.id}" data-occ-day="${esc(e.day)}">${P('occ_edit')}</button>
        <button class="danger" data-occ-cancel="${e.id}" data-occ-day="${esc(e.day)}">${P('occ_cancel')}</button>${e.occurrence_modified?`<button class="secondary" data-occ-text="${e.id}" data-occ-day="${esc(e.day)}">${esc(F('task_text_variants'))}</button>`:''}</div>`:'';
}
async function editOccurrenceText(button){
    const owner=me,epoch=apiSessionEpoch,childId=planChild;
    const live=()=>me===owner&&apiSessionEpoch===epoch&&tab==='planner'&&planChild===childId;
    const path='/free-text/occurrence/'+Number(button.dataset.occText)+'/'+encodeURIComponent(button.dataset.occDay);
    try{
        const state=await fam(path);
        if(!live()||!button.isConnected||modal.open)return;
        showFreeTextEditor(path,state,live,120,'title');
    }catch(error){if(live())toast(error.message)}
}
async function editPlanOccurrence(id,day){
    try{
        const path=occurrencePath(id,day),state=await planApi(path),e=state.event;
        if(!state.editable){toast(P('Occurrence not editable'));return}
        showForm(P('occ_edit')+' · '+fmt(day),
            `<p class="full muted">${P('occ_only_this_date')} · ${esc(e.timezone)}</p>`+
            planInput('title',e.title,'text','required maxlength="120"')+
            planInput('start_time',e.start_time.slice(0,5),'time','required')+
            planInput('end_time',e.end_time.slice(0,5),'time','required')+
            planInput('end_day_offset',e.end_day_offset,'number','min="0" max="366" required')+
            planInput('color',e.color,'color')+
            planInput('preparation',e.preparation,'number','min="0" max="1440" required')+
            planInput('travel',e.travel,'number','min="0" max="1440" required')+
            planInput('material',e.material.join(', '),'text','maxlength="2000"')+
            reminderMinutes(e.reminder_minutes),
            form=>planApi(path,'PUT',{revision:state.revision,event:{...e,title:s(form,'title'),
                start_time:s(form,'start_time'),end_time:s(form,'end_time'),end_day_offset:Number(form.get('end_day_offset')),
                color:s(form,'color'),preparation:Number(form.get('preparation')),travel:Number(form.get('travel')),
                material:s(form,'material').split(',').map(x=>x.trim()).filter(Boolean),
                reminder_minutes:readMinutes(form)}}));
    }catch(error){toast(error.message)}
}
async function cancelPlanOccurrence(id,day,source){
    if(!await confirmAction(source,P('occ_confirm_cancel'),P('occ_cancel'),true))return;
    try{
        const path=occurrencePath(id,day),state=await planApi(path);
        await planApi(path+'?revision='+state.revision,'DELETE');await render();
    }catch(error){toast(error.message)}
}
async function manageExceptions(id){
    try{
        const exceptions=await planApi('/series/'+Number(id)+'/exceptions');
        const options=exceptions.filter(x=>x.editable);
        const info=`<div class="full">${exceptions.length?exceptions.map(x=>`<p>${esc(fmt(x.day))} · ${esc(P('occ_'+x.status))}${x.editable?'':' · '+esc(P('occ_past'))}</p>`).join(''):esc(P('occ_none'))}</div>`;
        showForm(P('occ_exceptions'),info+(options.length?
            planSelect('occ_restore',options.map(x=>[x.day,fmt(x.day)+' · '+P('occ_'+x.status)]),options[0].day):
            `<p class="full muted">${P('occ_no_restorable')}</p>`),async form=>{
                if(!options.length)return true;
                const state=options.find(x=>x.day===s(form,'occ_restore'));
                if(!state||!await confirmAction($('#editor'),P('occ_confirm_restore'),P('occ_restore')))return false;
                return commitReviewedForm(()=>planApi(occurrencePath(id,state.day)+'/restore?revision='+state.revision,'POST'));
            });
        $('#editor button[type="submit"]').textContent=options.length?P('occ_restore'):P('occ_close');
    }catch(error){toast(error.message)}
}

function newHome(home=null){const childId=planChild;showForm(P(home?'Modifier':'new_home'),planInput('name',home?.name||'','text','required maxlength="80"')+planInput('color',home?.color||'#229d78','color'),f=>planApi('/homes'+(home?'/'+home.id:''),home?'PUT':'POST',{child_id:childId,name:s(f,'name'),color:s(f,'color')}));}
function simpleStay(r){
    const p=r.repeat;
    return r.priority===0&&p.frequency==='weekly'&&[1,2].includes(p.interval)&&!p.until&&!p.count&&
        !p.excluded?.length&&p.weekdays?.length===1&&p.weekdays[0]===(new Date(p.start+'T12:00:00Z').getUTCDay()+6)%7&&
        r.end_day_offset<=p.interval*7&&r.start_anchor==='fixed'&&r.end_anchor==='fixed'&&!r.start_offset&&!r.end_offset&&
        [r.start_time,r.end_time].every(t=>/^\d\d:\d\d(:00)?$/.test(t));
}
function ruleLabel(r,homes){
    const p=r.repeat,name=homes.find(h=>h.id===r.home_id)?.name||P('home_id');
    if(!simpleStay(r))return name+' · '+fmt(p.start)+' · '+P(p.frequency);
    const date=new Intl.DateTimeFormat(language,{weekday:'long',timeZone:'UTC'});
    const day=n=>date.format(new Date(dayPlus(p.start,n)+'T12:00:00Z'));
    return name+' · '+P(p.interval===2?'timetable_alternate':'stay_weekly')+' · '+day(0)+' '+r.start_time.slice(0,5)+' → '+day(r.end_day_offset)+' '+r.end_time.slice(0,5);
}
function newCustody(){
    if(!planHomes.length){toast(P('create_home_first'));return}
    const childId=planChild,owner=me?.id;
    showForm(P('new_custody'),planSelect('home_id',planHomes.map(home=>[home.id,home.name]),planHomes[0].id)+
        planSelect('priority',[[0,P('usual')],[10,P('special')],[20,P('exception')]],0)+
        planRepeat({start_time:'00:00',end_time:'00:00',end_day_offset:1})+
        planSelect('start_anchor',['fixed','first_class','last_class'],'fixed')+
        planSelect('end_anchor',['fixed','first_class','last_class'],'fixed')+
        planInput('start_offset',0,'number','min="-720" max="720" required')+
        planInput('end_offset',0,'number','min="-720" max="720" required'),
        form=>{
            const rule={...readSpan(form,childId),home_id:Number(form.get('home_id')),priority:Number(form.get('priority')),
                start_anchor:s(form,'start_anchor'),end_anchor:s(form,'end_anchor'),
                start_offset:Number(form.get('start_offset')),end_offset:Number(form.get('end_offset'))};
            return reviewCustody('/custody/create-review',{rule},$('#editor'),owner);
        });
    $('#editor button[type="submit"]').textContent=P('preview');
}
const planViews=[[1,'calendar_day'],[7,'calendar_week'],[31,'calendar_month'],[365,'calendar_year']];
let planView=7;

function calendarRange(length){
    const value=new Date(planFirst+'T12:00:00Z');
    if(length===7){
        const week=new Intl.Locale(language);
        const first=week.getWeekInfo?.().firstDay||week.weekInfo?.firstDay||1;
        planFirst=dayPlus(planFirst,-((value.getUTCDay()+7-first)%7));
    }else if(length===31){
        value.setUTCDate(1);
        planFirst=value.toISOString().slice(0,10);
        value.setUTCMonth(value.getUTCMonth()+1,0);
        planLast=value.toISOString().slice(0,10);
        return;
    }else if(length===365){
        planFirst=value.getUTCFullYear()+'-01-01';
        planLast=value.getUTCFullYear()+'-12-31';
        return;
    }
    planLast=dayPlus(planFirst,length-1);
    if(planFirst<'1900-01-01')planFirst='1900-01-01';
    if(planLast>'2200-12-31')planLast='2200-12-31';
}

function calendarOverview(events){
    const label=P('calendar_overview');
    if(!planView||planView===1)return '';
    const period=new Intl.DateTimeFormat(language,{month:'long',year:'numeric',timeZone:'UTC'});
    const dayLabel=new Intl.DateTimeFormat(language,{weekday:'long',month:'long',day:'numeric',timeZone:'UTC'});
    const weekdayLabel=new Intl.DateTimeFormat(language,{weekday:'short',timeZone:'UTC'});
    const dayDate=day=>new Date(day+'T12:00:00Z');
    const slots=new Map();
    for(const event of events){
        const key=planView===365?event.day.slice(0,7)+'-01':event.day;
        if(!slots.has(key))slots.set(key,[]);
        slots.get(key).push(event);
    }
    if(planView===365){
        const year=dayDate(planFirst).getUTCFullYear();
        return `<section class="card calendar-overview"><h2>${label} · ${year}</h2><div class="calendar-year">
          ${Array.from({length:12},(_,i)=>{
              const month=new Date(Date.UTC(year,i,1,12));
              const key=month.toISOString().slice(0,10);
              return `<button class="secondary calendar-cell" data-calendar-month="${key}">
                <strong>${esc(period.format(month))}</strong><span>${esc(localizedCount('event_count',slots.get(key)?.length||0))}</span></button>`;
          }).join('')}</div></section>`;
    }
    const cells=[];
    const firstDay=dayDate(planFirst);
    const headings=Array.from({length:7},(_,i)=>weekdayLabel.format(dayDate(dayPlus(planFirst,i))));
    if(planView===31){
        const week=new Intl.Locale(language);
        const first=week.getWeekInfo?.().firstDay||week.weekInfo?.firstDay||1;
        const padding=(firstDay.getUTCDay()+7-first)%7;
        for(let i=0;i<padding;i++)cells.push('<span class="calendar-pad" aria-hidden="true"></span>');
        for(let i=0;i<7;i++)headings[i]=weekdayLabel.format(dayDate(dayPlus(planFirst,i-padding)));
    }
    for(let day=planFirst;day<=planLast&&cells.length<42;day=dayPlus(day,1)){
        const date=dayDate(day);
        const list=slots.get(day)||[];
        cells.push(`<button class="secondary calendar-cell${day===today?' calendar-today':''}" data-calendar-day="${day}"
            aria-label="${esc(dayLabel.format(date))} · ${esc(localizedCount('event_count',list.length))}">
            <strong>${date.getUTCDate()}</strong>
            <span class="calendar-count" aria-hidden="true">${list.length||''}</span>
            ${list.slice(0,2).map(item=>`<span class="calendar-title">${esc(freeTextLabel(item))}</span>`).join('')}</button>`);
    }
    return `<section class="card calendar-overview"><h2>${label} · ${esc(period.format(firstDay))}</h2>
      <div class="calendar-days">${headings.map(day=>`<span class="calendar-weekday">${esc(day)}</span>`).join('')}
      ${cells.join('')}</div></section>`;
}

async function plannerView(){
 if(me.role==='parent'){users=await api('/users');const kids=users.filter(u=>u.role==='child'&&u.active);if(!kids.length){main.innerHTML=hero(P('Agenda'),P('Agenda'),P('create_child_first'));return}if(!kids.some(u=>u.id===planChild))planChild=kids[0].id;}else planChild=me.id;
 planFirst=planFirst||today;planLast=planLast||dayPlus(planFirst,6);const q=new URLSearchParams({child_id:planChild,first:planFirst,last:planLast});const hq='?child_id='+planChild;
 const homes=await planApi('/homes'+hq);if(!homes.some(h=>h.id===planHomeFilter))planHomeFilter=null;if(planHomeFilter!==null)q.set('home_id',String(planHomeFilter));
 const [a,ctx,stats]=await Promise.all([planApi('/agenda?'+q),planApi('/context?'+new URLSearchParams({child_id:planChild,at:new Date().toISOString()})),planApi('/stats?'+new URLSearchParams({child_id:planChild,first:dayPlus(today,-29),last:today}))]);planHomes=homes;
 let top=hero('',P('Agenda'),ctx.name||P(ctx.status),me.role==='parent'?`<button id="plan-add-event">${P('new_event')}</button>`:'');
 top+=`<section class="card planner-controls">${me.role==='parent'?`<label class="plan-selection" for="plan-child">${P('Enfant')}</label><select id="plan-child">${users.filter(u=>u.role==='child'&&u.active).map(u=>`<option value="${u.id}" ${u.id===planChild?'selected':''}>${esc(u.name)}</option>`).join('')}</select>`:''}${homes.length?`<label class="plan-selection" for="plan-home-filter">${P('home_id')}</label><select id="plan-home-filter"><option value="">${P('all_homes')}</option>${homes.map(h=>`<option value="${h.id}" ${h.id===planHomeFilter?'selected':''}>${esc(h.name)}</option>`).join('')}</select>`:''}<div class="row"><label>${P('start')} <input id="plan-first" type="date" min="1900-01-01" max="2200-12-31" required value="${esc(planFirst)}"></label><label>${P('until')} <input id="plan-last" type="date" min="${esc(planFirst)}" max="${[dayPlus(planFirst,366),'2200-12-31'].sort()[0]}" value="${esc(planLast)}"></label></div><div class="actions">${planViews.map(([n,key])=>`<button class="secondary" data-span="${n}" aria-pressed="${n===planView}">${P(key)}</button>`).join('')}<a class="secondary" href="/api/planner/export.ics?${esc(q.toString())}">${P('export_ics')}</a></div></section>`;
 top+=calendarOverview(a.events);
 if(a.manual_text_limited)top+=`<p class="card error">${esc(F('task_text_offline_limit'))}</p>`;
 if(a.conflicts.length)top+=`<section class="card error">${P('conflicts')}: ${a.conflicts.length}${a.conflicts_limited?'+ · '+esc(P('family_overlay_limit')):''}</section>`;
 top+=`<section class="planner-events">${a.events.length?a.events.map(e=>`<article class="card plan-event" style="--event:${esc(e.color)}"><div class="row"><div class="grow"><span class="eyebrow">${esc(P(e.kind))}</span><h2>${esc(freeTextLabel(e))}</h2><p>${esc(planClock(e.start))} → ${esc(planClock(e.end))}</p></div><span class="pill">${esc(e.context.name||P(e.context.status))}</span></div>${['holiday','public_holiday'].includes(e.kind)?'':`<div class="plan-times"><span>${P('prep_label')} <b>${esc(planClock(e.preparation))}</b></span><span>${P('departure')} <b>${esc(planClock(e.departure))}</b></span></div>`}${e.material.length?`<h3>${P('supplies')}</h3>${e.material.map((m,i)=>`<label class="plan-pack"><input type="checkbox" data-pack="${e.id}" data-day="${esc(e.day)}" data-item="${esc(m.name)}" ${m.checked?'checked':''}> ${esc(m.name)}</label>`).join('')}`:''}${e.reminders.length?`<p class="muted small">${P('scheduled_only')}: ${e.reminders.map(x=>esc(planClock(x))).join(' · ')}</p>`:''}${occurrenceActions(e)}</article>`).join(''):`<p class="card">${P('no_events')}</p>`}</section>`;
 const completed=stats.reduce((n,x)=>n+x.completed,0),total=stats.reduce((n,x)=>n+x.total,0);top+=`<section class="card"><h2>${P('personal_progress')}</h2>${progress(completed,total)}</section>`;
 if(me.role==='parent'){[planSeries,planRules]=await Promise.all([planApi('/series'+hq),planApi('/custody'+hq)]);top+=`<section class="card"><h2>${P('series')}</h2><div class="actions"><button class="secondary" id="plan-import">${P('import_csv')}</button><button class="secondary" id="plan-holidays">${P('import_holidays')}</button><button class="secondary" id="plan-task-context">${P('task_context')}</button><button class="secondary" id="plan-catalog">${P('custom_catalog')}</button></div>${planSeries.map(x=>`<div class="task row"><span class="grow">${esc(x.title)} · ${P(x.repeat.frequency)}</span><button class="secondary" data-edit-event="${x.id}">${P('Modifier')}</button><button class="secondary" data-occ-exceptions="${x.id}">${P('occ_exceptions')}</button><button class="secondary" data-series-history="${x.id}">${P('series_history')}</button><button class="danger" data-delete-event="${x.id}">${P('Archiver')}</button></div>`).join('')}</section><section class="card"><h2>${P('homes')}</h2><button id="plan-add-home">${P('new_home')}</button>${homes.map(h=>`<div class="task row"><span class="avatar" style="background:${esc(h.color)}" aria-hidden="true">⌂</span><span class="grow">${esc(h.name)}</span><button class="secondary" data-edit-home="${h.id}">${P('Modifier')}</button></div>`).join('')}<h2>${P('custody')}</h2><button id="plan-add-rule">${P('new_custody')}</button>${planRules.map(x=>`<div class="task row"><span class="grow">${esc(ruleLabel(x,homes))}</span><button class="danger" data-delete-rule="${x.id}">${P('Supprimer')}</button></div>`).join('')}</section>`;}
 main.innerHTML=top;
 const reload=()=>render();if($('#plan-child'))$('#plan-child').onchange=e=>{planChild=Number(e.target.value);planHomeFilter=null;reload()};if($('#plan-home-filter'))$('#plan-home-filter').onchange=e=>{planHomeFilter=e.target.value?Number(e.target.value):null;reload()};
 for(const input of [$('#plan-first'),$('#plan-last')]){
    input.onchange=()=>{
        // Keep invalid dates out of the route state so that controls stay usable.
        if(!input.reportValidity())return;
        if(input.id==='plan-first'){
            planFirst=input.value;
            if(planLast<planFirst||planLast>dayPlus(planFirst,366))planLast=planFirst;
        }else planLast=input.value||planFirst;
        planView=0;
        reload();
    };
    input.onblur=()=>{
        if(!input.validity.valid)input.value=input.id==='plan-first'?planFirst:planLast;
    };
 }
 main.querySelectorAll('[data-span]').forEach(x=>x.onclick=()=>{planView=Number(x.dataset.span);calendarRange(planView);reload()});
 main.querySelectorAll('[data-calendar-day],[data-calendar-month]').forEach(x=>x.onclick=()=>{
    planFirst=x.dataset.calendarDay||x.dataset.calendarMonth;
    planView=x.dataset.calendarDay?1:31;
    calendarRange(planView);
    reload();
 });
 main.querySelectorAll('[data-pack]').forEach(x=>x.onchange=async()=>{try{await planApi('/packing/'+x.dataset.pack,'PUT',{day:x.dataset.day,item:x.dataset.item,checked:x.checked})}catch(e){x.checked=!x.checked;toast(e.message)}});
 if(me.role==='parent'){
    main.querySelectorAll('[data-occ-edit]').forEach(x=>x.onclick=()=>editPlanOccurrence(x.dataset.occEdit,x.dataset.occDay));
    main.querySelectorAll('[data-occ-text]').forEach(x=>x.onclick=()=>editOccurrenceText(x));
    main.querySelectorAll('[data-occ-cancel]').forEach(x=>x.onclick=()=>cancelPlanOccurrence(x.dataset.occCancel,x.dataset.occDay,x));
    main.querySelectorAll('[data-occ-exceptions]').forEach(x=>x.onclick=()=>manageExceptions(x.dataset.occExceptions));
    main.querySelectorAll('[data-series-history]').forEach(x=>x.onclick=()=>showSeriesHistory(x.dataset.seriesHistory));
 }
 if(me.role==='parent'){ $('#plan-add-event').onclick=()=>editPlanEvent();$('#plan-import').onclick=importPlanCSV;$('#plan-holidays').onclick=importPlanHolidays;$('#plan-task-context').onclick=editTaskContext;$('#plan-catalog').onclick=editCustomCatalog;$('#plan-add-home').onclick=()=>newHome();main.querySelectorAll('[data-edit-home]').forEach(x=>x.onclick=()=>newHome(homes.find(h=>h.id===Number(x.dataset.editHome))));$('#plan-add-rule').onclick=()=>{
    if(!homes.length){newHome();return;}
    const id=planChild;
    SetupGuide.stay(users.find(k=>k.id===id),homes,()=>tab==='planner'&&planChild===id);
};main.querySelectorAll('[data-edit-event]').forEach(x=>x.onclick=()=>editPlanEvent(Number(x.dataset.editEvent)));for(const [attr,path] of [['delete-event','series'],['delete-rule','custody']])main.querySelectorAll('[data-'+attr+']').forEach(x=>x.onclick=async()=>{const subject=attr==='delete-event'?planSeries.find(row=>String(row.id)===x.dataset.deleteEvent)?.title:x.closest('.task')?.querySelector('.grow')?.textContent;if(!await confirmAction(x,[subject,P('confirm_remove')].filter(Boolean).join('\n'),P('Supprimer'),true))return;try{await planApi('/'+path+'/'+x.getAttribute('data-'+attr),'DELETE');reload()}catch(e){toast(e.message)}});}
}

function importReview(result){
 // Display the validated rows before any mutation; only an explicit second action commits.
 const rows=result.events; const body=`<p>${esc(result.source||'CSV')} · ${rows.length} ${P('series')}</p>${result.stale?`<p class="error">${P('stale_data')}</p>`:''}${result.source?`<p class="muted">${P('coverage_unknown')} ${esc(result.fetched_at||'')}</p>`:''}<div class="table-wrap"><table><thead><tr><th>${P('title')}</th><th>${P('start')}</th><th>${P('start_time')}</th></tr></thead><tbody>${rows.map(e=>`<tr><td>${esc(e.title)}</td><td>${esc(e.repeat.start)}</td><td>${esc(e.start_time)}</td></tr>`).join('')}</tbody></table></div>`;
 showForm(P('review_import'),body,()=>planApi('/import/confirm','POST',{child_id:rows[0].child_id,events:rows}));
}
function importPlanCSV(){showForm(P('import_csv'),`<div class="full"><p>${P('csv_format')}</p><label for="f-csv">CSV</label><textarea id="f-csv" name="csv" rows="8" required maxlength="250000" placeholder="title,date,start,end&#10;${esc(P('activity'))},${today},16:00,17:00"></textarea><input type="file" id="csv-file" aria-label="CSV" accept=".csv,text/csv"></div>`+planInput('timezone','Europe/Brussels'),async f=>{const r=await planApi('/import/csv/preview','POST',{child_id:planChild,content:s(f,'csv'),timezone:s(f,'timezone')});if(editor.isConnected&&modal.open)importReview(r);return false});const editor=$('#editor');editor.querySelector('[type=submit]').textContent=P('preview');$('#csv-file').onchange=async e=>{const file=e.target.files[0];if(!file)return;if(file.size>250000){toast(P('csv_too_large'));return}$('#f-csv').value=await file.text()};}
function importPlanHolidays(){holidayImportDialog(planChild,planFirst||today);}
async function editTaskContext(){try{const ts=(await api('/tasks')).filter(t=>t.active&&t.user_ids.includes(planChild));if(!ts.length){toast(P('no_tasks'));return}showForm(P('task_context'),planSelect('task',ts.map(t=>[t.id,taskTitle(t)]),ts[0].id)+planSelect('home_id',[['',P('all_homes')],...planHomes.map(h=>[h.id,h.name])],''),f=>planApi('/task-context/'+Number(f.get('task')),'PUT',{child_id:planChild,home_id:nullable(f,'home_id')===null?null:Number(f.get('home_id'))}));}catch(e){toast(e.message)}}
async function editCustomCatalog(){try{const list=await planApi('/catalog');const opts=[['',P('new_item')],...list.map(x=>[x.id,x.labels[language]||Object.values(x.labels)[0]])];showForm(P('custom_catalog'),planSelect('item',opts,'')+planSelect('kind',['task','subject','activity','material'],'task')+labelFields()+planInput('color','#4385dc','color'),f=>{const id=nullable(f,'item');const labels=Object.fromEntries(Object.keys(LANGS).filter(k=>s(f,k).trim()).map(k=>[k,s(f,k)]));return planApi('/catalog'+(id?'/'+id:''),id?'PUT':'POST',{kind:s(f,'kind'),labels,color:s(f,'color')})});$('#f-item').onchange=e=>{const x=list.find(x=>String(x.id)===e.target.value);$('#f-kind').value=x?.kind||'task';$('#f-color').value=x?.color||'#4385dc';for(const k of Object.keys(LANGS))$('#f-'+k).value=x?.labels[k]||''};}catch(e){toast(e.message)}}
