'use strict';
// This is navigation, never an administrative draft. Only the existing editors
// save anything, with their normal validation, review and authentication.
const SetupGuide=(()=>{
    const steps=[
        ['Comptes familiaux','setup_children'],
        ['homes','setup_homes',true],
        ['school_sync','setup_school',true],
        ['Routines','setup_routines'],
        ['Tâches','setup_tasks'],
        ['Appareils','setup_devices',true],
        ['family_calendar','setup_week']
    ];
    let guide=null, familyZone='Europe/Brussels';
    function setZone(zone){familyZone=zone||'Europe/Brussels';}
    const allowed=()=>me?.role==='parent'&&!me.scoped&&!offlineMode;
    const live=g=>g&&guide===g&&allowed()&&me===g.owner&&apiSessionEpoch===g.epoch;
    const text=key=>esc(tr(key));
    function reset(){
        guide=null;
        document.getElementById('setup-guide')?.remove();
    }
    function command(key,action,style='secondary'){
        return '<button type="button" class="'+style+'" data-setup="'+action+'" '+
            (action==='close'?'':'data-requires-server')+'>'+text(key)+'</button>';
    }
    function everyOtherWeek(g){
        const child=g.kids.find(k=>k.id===g.child);
        if(child)stay(child,g.homes,()=>live(g)&&g.child===child.id);
    }
    function stay(child,homes,valid,original=null){
        if(!child||!homes.length||!valid())return;
        const old=original?.rule,zone=old?.timezone||familyZone,owner=me.id;
        const dateFormat=new Intl.DateTimeFormat(language,{timeZone:'UTC',weekday:'short',day:'numeric',month:'short'});
        const civil=d=>dateFormat.format(new Date(d+'T12:00:00Z'));
        const options=homes.map(h=>[h.id,h.name]);
        const selected=old?.home_id??(homes.length===1?homes[0].id:'');
        if(!selected)options.unshift(['','—']);
        const mode=old?.repeat.interval===1?'1':'2';
        const first=old?.repeat.start||'';
        showForm(tr('custody'),
            '<p class="full guide-who">'+glyph('calendar')+esc(child.name)+'</p>'+
            planSelect('home_id',options,selected)+
            planSelect('frequency',[['2',tr('timetable_alternate')],['1',tr('stay_weekly')]],mode)+
            '<div class="full stay-line">'+field('start',tr('stay_first'),input('start',first,'date','required min="1900-01-01" max="2200-11-26"'))+
            field('start_time',tr('start_time'),input('start_time',old?.start_time.slice(0,5)||'16:00','time','required'))+'</div>'+
            '<div class="full stay-line">'+field('leave',tr('stay_last'),input('leave',first?dayPlus(first,old.end_day_offset):'','date','required'))+
            field('end_time',tr('end_time'),input('end_time',old?.end_time.slice(0,5)||'08:00','time','required'))+'</div>'+
            '<div class="full stay-summary" role="status" aria-live="polite"></div>'+
            (!old?'<button type="button" class="quiet full" id="custom-stay">'+text('stay_other')+'</button>':''),
            form=>{
                const start=s(form,'start'),home=Number(form.get('home_id'));
                if(!valid()||!homes.some(h=>h.id===home))throw Error(tr('Vérifie les champs du formulaire.'));
                const rule={child_id:child.id,home_id:home,timezone:zone,priority:0,
                    repeat:{frequency:'weekly',interval:Number(form.get('frequency')),start,weekdays:[(new Date(start+'T12:00:00Z').getUTCDay()+6)%7]},
                    start_time:s(form,'start_time'),end_time:s(form,'end_time'),end_day_offset:distance(),
                    start_anchor:'fixed',end_anchor:'fixed',start_offset:0,end_offset:0};
                const review={zone,label:fields.frequency.selectedOptions[0].textContent,child:child.name};
                if(old)return reviewCustody('/custody/'+original.id+'/review',{revision:original.revision,rule},editor,owner,review);
                return reviewCustody('/custody/create-review',{rule},editor,owner,review);
            });
        const editor=$('#editor'),fields=editor.elements;
        fields.home_id.required=true;
        editor.querySelector('[type=submit]').textContent=tr('preview');
        if(!old)editor.querySelector('#custom-stay').onclick=()=>{
            if(valid()){planHomes=homes;planChild=child.id;newCustody();}
        };
        let duration=old?.end_day_offset??7;
        function distance(){return (fields.leave.valueAsNumber-fields.start.valueAsNumber)/86400000;}
        function update(e){
            const start=fields.start.value,arrival=fields.start_time.value,departure=fields.end_time.value;
            const summary=editor.querySelector('.stay-summary'),step=Number(fields.frequency.value)*7;
            fields.leave.disabled=!start;
            summary.textContent=tr('stay_hint');
            if(!start||!fields.start.validity.valid)return;
            if(e?.target===fields.start)fields.leave.value=dayPlus(start,duration);
            fields.leave.min=start;fields.leave.max=dayPlus(start,step);
            const days=distance();
            fields.end_time.setCustomValidity('');
            if(!fields.leave.validity.valid||!Number.isInteger(days))return;
            duration=days;
            if(!arrival||!departure)return;
            if((days===0&&departure<=arrival)||(days===step&&departure>arrival)){
                fields.end_time.setCustomValidity(tr('stay_range'));
                summary.textContent=tr('stay_range');return;
            }
            summary.innerHTML='<strong>'+text('stay_next')+'</strong><ol>'+[0,step,2*step].map(offset=>
                '<li><span>'+esc(civil(dayPlus(start,offset)))+' <b>'+esc(arrival)+'</b></span>'+
                '<span> → '+esc(civil(dayPlus(start,offset+duration)))+' <b>'+esc(departure)+'</b></span></li>').join('')+'</ol>';
        }
        editor.addEventListener('input',update);
        editor.addEventListener('change',update);
        update();
    }
    function panel(g){
        const i=g.step, [key,help,optional]=steps[i];
        const childRequired=i!==0&&i!==3&&!g.child;
        const picker=[1,2,4,5].includes(i)&&g.kids.length?
            '<label for="setup-child">'+text('Enfant')+'</label><select data-requires-server id="setup-child">'+
            g.kids.map(k=>'<option value="'+k.id+'" '+(k.id===g.child?'selected':'')+'>'+esc(k.name)+'</option>').join('')+'</select>':'';
        const primary=(key,action)=>command(key,action,'');
        let actions='';
        if(childRequired)actions=primary('+ Nouveau compte','child');
        else if(i===0)actions=primary('+ Nouveau compte','child')+(g.child?command('Comptes','users'):'');
        else if(i===1){
            actions=!g.homes.length?primary('new_home','home'):
                (g.done[1]?primary('custody_tools','custody_tools')+command('timetable_alternate','alternate'):
                    primary('new_custody','alternate')+command('custody_tools','custody_tools'))+
                command('stay_other','custody')+command('new_home','home');
        }else if(i===2)actions=primary('school_online','school_online')+schoolLocalChoices('setup')+command('school_other','school_sync');
        else if(i===3)actions=primary('+ Nouvelle routine','routine')+command('Routines','routines');
        else if(i===4)actions=g.done[3]?primary('+ Nouvelle tâche','task')+command('Tâches','tasks'):primary('+ Nouvelle routine','routine');
        else if(i===5)actions=primary('Associer un appareil','devices');
        else actions=primary('family_calendar','family_calendar');
        const summary=i===0?g.kids.map(k=>k.name):i===1&&g.child?g.homes.map(h=>h.name):i===3?g.routines:[];
        return '<div class="setup-copy"><h3 id="setup-step-title" tabindex="-1">'+text(key)+'</h3>'+
            (i===1&&g.homes.length&&g.child?'<p>'+text(g.done[1]?'setup_done':'stay_hint')+'</p>'+
                (g.rules||[]).map(r=>'<p class="stay-saved">'+esc(ruleLabel(r,g.homes))+'</p>').join(''):
            '<p>'+text(childRequired?'create_child_first':i===4&&!g.done[3]?'setup_routines':help)+'</p>')+
            (summary.length?'<p class="muted">'+esc(summary.join(' · '))+'</p>':'')+picker+
            '<div class="actions setup-actions">'+actions+'</div></div>'+
            '<div class="actions setup-actions">'+(i?command('setup_previous','previous'):'')+
            (i===steps.length-1?command('setup_finish','finish'):
                command(optional&&!g.done[i]?'setup_skip':'setup_next','next'))+'</div>';
    }
    function draw(g,focus=false){
        if(!live(g))return;
        const el=document.createElement('section');
        el.id='setup-guide';
        el.className='card setup-guide';
        el.setAttribute('aria-label',tr('family_welcome'));
        const close=command('setup_close','close','quiet');
        if(tab!==g.page){
            el.classList.add('setup-resume');
            el.innerHTML='<div class="setup-head"><strong>'+text(steps[g.step][0])+'</strong>'+
                '<div class="actions">'+command('setup_resume','resume')+close+'</div></div>';
        }else{
            const heading='<div class="setup-head"><h2 tabindex="-1">'+text('family_welcome')+'</h2>'+close+'</div>';
            const position=(g.step+1)+' / '+steps.length;
            el.innerHTML=heading+
                '<div class="row"><label for="setup-progress">'+text('Progression')+' · '+position+'</label>'+
                '<progress id="setup-progress" value="'+(g.step+1)+'" max="'+steps.length+'"></progress></div>'+
                '<ol class="setup-steps">'+steps.map(([title,,optional],i)=>
                    '<li><button type="button" class="setup-step secondary'+(g.done[i]?' is-done':'')+'" '+
                    (i===g.step?'aria-current="step" ':'')+'data-setup="step" data-index="'+i+'" data-requires-server>'+
                    '<span class="setup-number" aria-hidden="true">'+(g.done[i]?'✓':i+1)+'</span>'+
                    '<span>'+text(title)+(g.done[i]||optional?'<small class="sub">'+text(g.done[i]?'setup_done':'setup_optional')+'</small>':'')+
                    '</span></button></li>').join('')+'</ol>'+
                '<div class="setup-panel" aria-live="polite">'+(g.error?
                    '<p class="error" role="alert">'+esc(g.error)+'</p>'+command('Réessayer','retry'):
                    g.loading?'<p role="status">'+text('calendar_loading')+'</p>':panel(g))+'</div>';
        }
        const old=main.querySelector('#setup-guide');
        if(old)old.replaceWith(el);else main.prepend(el);
        const step=el.querySelector('[aria-current=step]');
        if(step){
            const list=step.closest('ol');
            list.scrollLeft+=step.getBoundingClientRect().left-list.getBoundingClientRect().left-(list.clientWidth-step.offsetWidth)/2;
        }
        AdminConnection.apply();
        if(focus&&!modal.open){
            const target=el.querySelector(focus==='child'?'#setup-child':'#setup-step-title')||el.querySelector('h2');
            target?.focus({preventScroll:true});
            if(target)target.scrollIntoView({block:'center'});
        }
    }
    async function refresh(g,{initial=false,focus=true}={}){
        const ticket=++g.ticket;
        g.error='';g.loading=true;draw(g);
        try{
            // Keep only the presentation data needed to step back and forth.
            // Re-read after the editor or another page may have changed it.
            if(initial||g.dirty||!g.assigned){
                const [members,periods,definitions]=await Promise.all([api('/users'),api('/routines'),api('/tasks')]);
                if(!live(g)||ticket!==g.ticket)return;
                const kids=members.filter(k=>k.role==='child'&&k.active);
                const added=g.adding&&kids.find(k=>!g.kids.some(old=>old.id===k.id));
                const assigned=new Set(definitions.filter(t=>t.active&&!t.personal_owner).flatMap(t=>t.user_ids));
                const firstMissing=kids.find(k=>!assigned.has(k.id));
                const child=added?.id??kids.find(k=>k.id===g.child)?.id??firstMissing?.id??kids[0]?.id??null;
                if(child!==g.child)g.done=[];
                g.kids=kids.map(({id,name})=>({id,name}));g.child=child;
                g.routines=periods.filter(r=>r.active).map(routineLabel);
                g.assigned=assigned;
                g.adding=false;g.dirty=false;
            }
            const child=g.child;
            g.done[0]=!!child;
            g.done[3]=g.routines.length>0;
            g.done[4]=g.assigned.has(child);
            if(initial)g.step=!child?0:!g.done[3]?3:!g.done[4]?4:6;
            // Optional information is read lazily, only for the selected child.
            const query='?child_id='+child;
            if(child&&g.step===1){
                const [homes,rules]=await Promise.all([planApi('/homes'+query),planApi('/custody'+query)]);
                if(!live(g)||ticket!==g.ticket)return;
                g.homes=homes;g.rules=rules;g.done[1]=!!homes.length&&!!rules.length;
            }else if(child&&g.step===2){
                const [profiles,dates]=await Promise.all([fam('/school-profiles'+query),mhApi(query)]);
                if(!live(g)||ticket!==g.ticket)return;
                g.done[2]=profiles.some(p=>p.enabled)||dates.some(d=>d.last>=today);
            }else if(child&&g.step===5){
                const devices=await api('/devices');
                if(!live(g)||ticket!==g.ticket)return;
                g.done[5]=devices.some(d=>d.user_id===child&&d.paired);
            }
        }catch(e){
            if(e.stale||!live(g)||ticket!==g.ticket)return;
            g.error=e.message||tr('Erreur');
        }
        if(!live(g)||ticket!==g.ticket)return;
        g.loading=false;draw(g,focus);
    }
    async function open(){
        if(!allowed()||modal.open)return;
        const guard=apiGuard(),page=tab;
        try{
            await AdminConnection.requireOnline();guard();
            if(!allowed()||tab!==page||modal.open)return;
            const initial=!live(guide);
            if(initial)guide={owner:me,epoch:apiSessionEpoch,kids:[],homes:[],routines:[],done:[],step:0,ticket:0};
            guide.page=page;guide.dirty=true;
            await refresh(guide,{initial});
        }catch(e){if(!e.stale)toast(e.message);}
    }
    function mount(){
        const g=guide;
        if(!live(g)){if(g)reset();return;}
        if(g.destination===tab){
            const target=g.target&&main.querySelector(g.target);
            if(target){
                if(target.id==='pair-child'&&Array.from(target.options).some(o=>Number(o.value)===g.child))target.value=String(g.child);
                if(!target.matches('select,button,input'))target.tabIndex=-1;
                target.focus();
            }
            g.destination=null;
        }
        // A page render may finish while open() is still choosing the first
        // incomplete step. Redraw it without superseding that initial read.
        if(tab===g.page&&g.dirty&&!g.loading){
            void refresh(g);
        }else draw(g);
    }
    function navigate(g,route,section=null){
        if(section){
            extSection=section;
            extChild=g.child;
        }
        g.dirty=true;g.destination=route;
        g.target=route==='devices'?'#pair-child':route==='extended'?'#ext-content h2':'';
        if(tab===route)void render();else location.hash=route;
    }
    async function act(g,button,action){
        if(!live(g)||!button.isConnected||modal.open)return;
        if(action==='close'||action==='finish'){
            reset();
            if(action==='finish'&&tab!=='today')location.hash='today';
            else main.querySelector('[data-setup-open]')?.focus();
            return;
        }
        if(g.pending||button.disabled||g.loading)return;
        g.pending=true;
        const current=apiGuard(),page=tab;
        const check=()=>{current();return live(g)&&page===tab&&button.isConnected&&!modal.open;};
        try{
            if(!AdminConnection.current())await AdminConnection.requireOnline();
            if(!check())return;
            if(action==='resume'){navigate(g,g.page);return;}
            if(['users','tasks','routines','devices'].includes(action)){navigate(g,action);return;}
            if(['school_sync','custody_tools','family_calendar'].includes(action)){navigate(g,'extended',action);return;}
            if(['step','previous','next','retry','choose-child'].includes(action)){
                if(action==='choose-child'){
                    const child=Number(button.value);
                    if(!g.kids.some(k=>k.id===child))return;
                    g.child=child;g.done=[];
                }else if(action!=='retry'){
                    const step=action==='step'?Number(button.dataset.index):g.step+(action==='next'?1:-1);
                    if(!steps[step])return;
                    g.step=step;
                }
                await refresh(g,{focus:action==='choose-child'?'child':true});return;
            }
            if(action==='task'){
                const data=await Promise.all([api('/users'),api('/routines'),api('/tasks')]);
                if(!check())return;
                if(!data[0].some(k=>k.id===g.child&&k.active&&k.role==='child')||!data[1].some(r=>r.active)){
                    g.dirty=true;await refresh(g);return;
                }
                [users,routines,tasks]=data;
                editTask(null);
                document.getElementById('editor').elements['user'+g.child].checked=true;
            }else if(action==='child'){
                g.adding=true;editUser(null);
            }else if(action==='routine')editRoutine(null);
            else if(action==='school_online')chooseSchool(g.child,g.kids);
            else if(action==='alternate')everyOtherWeek(g);
            else if(action==='fwb_published'||action==='flanders_published')manualHolidayFile(g.child,action,g.kids);
            else if(action==='home'||action==='custody'){
                planChild=g.child;planHomes=g.homes;planHomeFilter=null;
                if(action==='home')newHome();else newCustody();
            }
            if(modal.open)g.dirty=true;
        }catch(e){if(!e.stale&&live(g))toast(e.message);}
        finally{g.pending=false;}
    }
    document.addEventListener('click',event=>{
        const trigger=event.target.closest('button[data-setup-open],#setup-guide button[data-setup]');
        if(!trigger||trigger.disabled)return;
        if(trigger.hasAttribute('data-setup-open'))void open();
        else void act(guide,trigger,trigger.dataset.setup);
    });
    document.addEventListener('change',event=>{
        if(event.target.id==='setup-child')void act(guide,event.target,'choose-child');
    });
    window.addEventListener('offline',reset);
    return {open,mount,reset,setZone,stay,zone:()=>familyZone};
})();
