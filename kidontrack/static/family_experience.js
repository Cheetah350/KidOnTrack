'use strict';
const rewardsApi=(p='',m='GET',b)=>api('/rewards'+p,m,b);
function rewardEditor(goal,childId){
    const value=goal||{};
    showForm(F(goal?'Modifier':'reward_new'),
        extText('title',value.title||'','text','required maxlength="100"')+
        extText('reward_label',value.reward||'','text','required maxlength="160"')+
        extText('start',value.start_day||today,'date','required')+
        extText('reward_target',value.target||10,'number','min="1" max="1000" required'),
        form=>rewardsApi(goal?'/'+goal.id:'',goal?'PUT':'POST',{
            child_id:childId,title:s(form,'title'),reward:s(form,'reward_label'),
            start_day:s(form,'start'),target:Number(s(form,'reward_target'))
        }));
}
async function showRewards(element,childId,isParent){
    const items=await rewardsApi('?child_id='+Number(childId));
    element.innerHTML='<h2>'+esc(F('rewards'))+'</h2><p class="muted">'+esc(F('reward_explain'))+'</p>'+
        (isParent?extButton('reward-add','reward_new'):'')+
        '<div class="reward-grid">'+(items.length?items.map(goal=>{
            const done=goal.granted?F('reward_granted'):goal.achieved?F('reward_achieved'):F('reward_in_progress');
            const actions=goal.granted?'':isParent?
                '<button class="secondary" data-reward-edit="'+goal.id+'">'+esc(F('Modifier'))+'</button>'+
                '<button class="secondary" data-reward-archive="'+goal.id+'">'+esc(F('Archiver'))+'</button>'+
                (goal.achieved?'<button data-reward-grant="'+goal.id+'">'+esc(F('reward_grant'))+'</button>':''):
                goal.achieved&&!goal.requested?'<button data-reward-request="'+goal.id+'">'+esc(F('reward_request'))+'</button>':'';
            return '<article class="reward-card"><div class="eyebrow">'+esc(done)+'</div><h3>'+esc(goal.title)+'</h3><p>'+esc(goal.reward)+'</p>'+
                progress(Math.min(goal.progress,goal.target),goal.target)+'<p class="muted small">'+esc(fmt(goal.start_day))+
                (goal.requested&&!goal.granted?' · '+esc(F('reward_requested')):'')+'</p><div class="actions">'+actions+'</div></article>';
        }).join(''):'<p class="muted">'+esc(F('reward_empty'))+'</p>')+'</div>';
    if(isParent)$('#reward-add').onclick=()=>rewardEditor(null,childId);
    element.querySelectorAll('[data-reward-edit]').forEach(x=>x.onclick=()=>rewardEditor(items.find(g=>g.id===Number(x.dataset.rewardEdit)),childId));
    for(const [attr,method,suffix,key] of [['archive','DELETE','','confirm_remove'],['grant','POST','/grant','reward_confirm_grant'],['request','POST','/request','reward_confirm_request']]){
        element.querySelectorAll('[data-reward-'+attr+']').forEach(button=>button.onclick=async()=>{
            if(!await confirmAction(button,F(key),button.textContent,attr==='archive'))return;
            button.disabled=true;
            try{await rewardsApi('/'+Number(button.getAttribute('data-reward-'+attr))+suffix,method);await showRewards(element,childId,isParent);}
            catch(e){toast(e.message)}finally{button.disabled=false}
        });
    }
}
function historicalEventTitle(event){
    const title=freeTextLabel(event);
    return title===event.title?title:title+' ('+event.title+')';
}
async function showSeriesHistory(id){
    const owner=me,epoch=apiSessionEpoch,childId=planChild;
    const live=()=>me===owner&&apiSessionEpoch===epoch&&tab==='planner'&&planChild===childId;
    try{
        const path='/series-history/'+Number(id);
        let versions=await fam(path+'?presentation=true');
        if(!live()||modal.open)return;
        if(!versions.length){toast(F('series_history_empty'));return}
        const labels={baseline:'history_baseline',exception_baseline:'history_baseline',create:'history_create',
            series:'history_series',exception:'history_exception',restore:'history_restore',
            presentation_baseline:'history_baseline',manual_text:'task_text_variants'};
        const choices=()=>versions.map((row,index)=>[index,new Date(row.changed).toLocaleString(language)+' · '+F(labels[row.action]||'history_series')+(row.day?' · '+fmt(row.day):'')+' · #'+(row.presentation_revision??row.id)]);
        showForm(F('series_history'),field('history_revision',F('series_history'),select('history_revision',choices(),0))+
            '<div class="full actions"><button type="button" class="secondary" id="series-first" hidden>'+esc(F('checklist_first_page'))+'</button>'+
            '<button type="button" class="secondary" id="series-next" '+(versions.length<100?'hidden':'')+'>'+esc(F('checklist_next_page'))+'</button></div>'+
            '<div id="series-snapshot" class="full history-snapshot" aria-live="polite"></div>',
            ()=>true);
        $('#editor button[type="submit"]').textContent=F('occ_close');
        let serial=0,loading=false;
        const editor=$('#editor'),picker=$('#f-history_revision'),first=$('#series-first'),next=$('#series-next');
        const active=()=>live()&&modal.open&&editor.isConnected&&$('#editor')===editor;
        async function page(initial){
            if(loading||!active())return;
            loading=true;first.disabled=next.disabled=picker.disabled=true;
            try{
                const last=versions[versions.length-1];
                const cursor=initial?'':last.presentation_revision!==null?'&before='+last.presentation_revision:'&before_series='+last.id;
                const rows=await fam(path+'?presentation=true'+cursor);
                if(!active())return;
                if(!rows.length){next.hidden=true;return;}
                versions=rows;
                picker.replaceChildren(...choices().map(([value,label])=>new Option(label,String(value))));
                picker.value='0';first.hidden=initial;next.hidden=versions.length<100;
                await display();
            }catch(e){if(active())toast(e.message)}
            finally{loading=false;if(active()){first.disabled=next.disabled=picker.disabled=false;}}
        }
        first.onclick=()=>void page(true);next.onclick=()=>void page(false);
        async function display(){
            const target=$('#series-snapshot'),seq=++serial;
            try{
                const selected=versions[Number($('#f-history_revision').value)];
                if(!selected)return;
                const data=await fam(path+'/'+selected.id+(selected.presentation_revision?'?presentation_revision='+selected.presentation_revision:''));
                if(seq!==serial||!active()||!target.isConnected)return;
                const e=data.series;
                const period=fmt(e.repeat.start)+(e.repeat.until?' → '+fmt(e.repeat.until):'');
                target.innerHTML='<p class="muted">'+esc(F('history_scope_warning'))+'</p>'+
                    (!data.presentation_known?'<p class="muted">'+esc(F('history_text_unknown'))+'</p>':'')+
                    (data.manual_text_limited?'<p class="muted">'+esc(F('task_text_offline_limit'))+'</p>':'')+
                    '<h3>'+esc(historicalEventTitle(e))+'</h3><p>'+esc(period)+' · '+esc(F(e.repeat.frequency))+'</p>'+
                    '<p>'+esc(e.start_time)+' → '+esc(e.end_time)+' · '+esc(e.timezone)+'</p>'+
                    (data.archived?'<p>'+esc(F('Archiver'))+'</p>':'')+
                    '<h3>'+esc(F('occ_exceptions'))+'</h3>'+
                    (Object.entries(data.exceptions).map(([day,v])=>'<p>'+esc(fmt(day))+' · '+esc(v?historicalEventTitle(v)+' · '+v.start_time+'–'+v.end_time:F('occ_cancelled'))+'</p>').join('')||'<p>'+esc(F('occ_none'))+'</p>');
            }catch(e){if(seq===serial&&active()&&target.isConnected)target.textContent=e.message}
        }
        picker.onchange=display;
        await display();
    }catch(error){if(live())toast(error.message)}
}
function toolGroups(sections){
    const groups=[
        ['tools_daily',['tomorrow','notes','timer','rewards']],
        ['tools_planning',['family_calendar','school_sync','documents','advanced_tasks','event_settings','custody_tools']],
        ['tools_personal',['appearance','push','catalog_edit','templates']],
        ['tools_admin',['coparents','integrations','calendar_sync']]
    ];
    return groups.map(([label,keys])=>{
        const list=keys.filter(k=>sections.includes(k));
        if(!list.length)return '';
        return '<div class="tool-group"><h3>'+esc(F(label))+'</h3><div class="tool-buttons">'+list.map(x=>
            '<button type="button" class="'+(x===extSection?'':'secondary')+'" data-section="'+x+'" aria-pressed="'+(x===extSection)+'">'+esc(F(x))+'</button>').join('')+'</div></div>';
    }).join('');
}

function vacationEditor(holidays,homes,childId,linked=null){
    if(!holidays.length||homes.length<2){toast(F('vacation_requirements'));return}
    const v=linked?.plan||{},id=linked?.event_id||holidays[0].id;
    const localInput=value=>{
        if(!value)return '';
        const d=new Date(value);
        if(!Number.isFinite(d.getTime()))return '';
        return new Date(d.getTime()-d.getTimezoneOffset()*60000).toISOString().slice(0,16);
    };
    showForm(F(linked?'vacation_revise':'vacation_split'),
        (linked?'<p class="full muted">'+esc(F('vacation_replace_rules'))+': '+linked.rules.length+'</p>':'')+
        extSelect('event_id',holidays.filter(e=>!linked||e.id===id).map(e=>[e.id,e.title+' · '+fmt(e.repeat.start)]),id)+
        extSelect('home_a',homes.map(h=>[h.id,h.name]),v.home_a||homes[0].id)+
        extSelect('home_b',homes.map(h=>[h.id,h.name]),v.home_b||homes[1].id)+
        extText('transfer',localInput(v.transfer),'datetime-local','required')+
        '<p class="full muted">'+esc(F('vacation_transfer_zone'))+': '+esc(Intl.DateTimeFormat().resolvedOptions().timeZone)+'</p>'+
        extText('reference_year',v.reference_year||new Date().getFullYear(),'number','min="1900" max="2200"')+
        field('first_home_a',F('vacation_first_home_a'),check('first_home_a',F('vacation_first_home_a'),v.first_home_a!==false))+
        field('alternate_year',F('alternate_year'),check('alternate_year',F('alternate_year'),!!v.alternate_year)),
        async form=>{
            const b={child_id:childId,event_id:Number(s(form,'event_id')),home_a:Number(s(form,'home_a')),home_b:Number(s(form,'home_b')),
                transfer:new Date(s(form,'transfer')).toISOString(),reference_year:Number(s(form,'reference_year')),
                alternate_year:on(form,'alternate_year'),first_home_a:on(form,'first_home_a')};
            const editor=$('#editor');
            const r=await reviewPreview(editor,()=>fam('/vacation-split','POST',b));
            if(!r)return false;
            if(r.issues.length){toast(F('Resolve custody conflicts before applying vacation plan'));return false}
            const text=r.rules.map(x=>homes.find(h=>h.id===x.home_id)?.name+' '+x.repeat.start+' '+x.start_time+' → '+dayPlus(x.repeat.start,x.end_day_offset)+' '+x.end_time).join('\n');
            if(!await confirmAction(editor,text+'\n'+F('vacation_replace_rules')+': '+r.replaces.length,F('Enregistrer')))return false;
            return commitReviewedForm(()=>fam('/vacation-split','POST',{...b,confirm:true,revision:r.revision}));
        });
}

function annualVacationEditor(holidays,homes,childId,element,policy=null){
    if(!holidays.length||homes.length<2){toast(F('vacation_requirements'));return;}
    const owner=me,epoch=extViewEpoch;
    const live=()=>element.isConnected&&me===owner&&owner?.role==='parent'&&!owner.scoped&&extViewEpoch===epoch&&extChild===childId;
    if(!live())return;
    const defaults=policy?.plan||{};
    showForm(F('vacation_annual'),
        '<p class="full muted">'+esc(F('vacation_annual_help'))+'</p><fieldset class="full checks"><legend>'+esc(F('vacation_split'))+'</legend>'+
        holidays.map(e=>check('annual-holiday-'+e.id,e.title+' · '+fmt(e.repeat.start),false)).join('')+'</fieldset>'+
        extSelect('home_a',homes.map(h=>[h.id,h.name]),defaults.home_a??homes[0].id)+
        extSelect('home_b',homes.map(h=>[h.id,h.name]),defaults.home_b??homes[1].id)+
        extText('vacation_transfer_day',defaults.transfer_day??0,'number','min="0" max="365" required')+
        extText('transfer',(defaults.transfer_time||'12:00').slice(0,5),'time','required')+
        extText('reference_year',defaults.reference_year??new Date().getFullYear(),'number','min="1900" max="2200" required')+
        field('first_home_a',F('vacation_first_home_a'),check('first_home_a',F('vacation_first_home_a'),defaults.first_home_a!==false))+
        field('alternate_year',F('alternate_year'),check('alternate_year',F('alternate_year'),defaults.alternate_year!==false))+
        field('save_policy',F('vacation_save_policy'),check('save_policy',F('vacation_save_policy'),!!policy))+
        '<p class="full muted">'+esc(F('vacation_policy_help'))+'</p>',
        async form=>{
            if(!live())return false;
            const event_ids=holidays.filter(e=>form.has('annual-holiday-'+e.id)).map(e=>e.id);
            if(!event_ids.length||event_ids.length>5)throw Error(F('Vérifie les champs du formulaire.'));
            const body={child_id:childId,event_ids,home_a:Number(s(form,'home_a')),home_b:Number(s(form,'home_b')),
                transfer_day:Number(s(form,'vacation_transfer_day')),transfer_time:s(form,'transfer'),reference_year:Number(s(form,'reference_year')),
                first_home_a:on(form,'first_home_a'),alternate_year:on(form,'alternate_year'),save_policy:on(form,'save_policy'),
                ...(policy?{policy_id:policy.id,policy_revision:policy.revision}:{})};
            const editor=$('#editor'),result=await fam('/vacation-annual-review','POST',body);
            if(!live()||!modal.open||$('#editor')!==editor)return false;
            if(result.issues){toast(F('Resolve custody conflicts before applying vacation plan'));return false;}
            showForm(F('preview')+' · '+F('vacation_annual'),result.reports.map(report=>
                '<article class="note full"><h3>'+esc(report.title+' · '+report.year)+'</h3>'+
                report.segments.map(segment=>'<p>'+esc(planClock(segment.start)+' – '+planClock(segment.end)+' · '+(segment.name||F(segment.status)))+'</p>').join('')+'</article>').join(''),
                ()=>live()?fam('/vacation-annual-review','POST',{...body,confirm:true,revision:result.revision}):false);
            return false;
        });
}

async function renderAnnualPolicies(element,childId,homes){
    const owner=me,epoch=extViewEpoch;
    const live=()=>element.isConnected&&me===owner&&owner?.role==='parent'&&!owner.scoped&&extViewEpoch===epoch&&extChild===childId;
    const policies=await fam('/vacation-policies?child_id='+childId);
    if(!live())return;
    element.innerHTML='<h3>'+esc(F('vacation_policies'))+'</h3><p class="muted">'+esc(F('vacation_policy_help'))+'</p>'+
        policies.map((policy,i)=>'<article class="note"><b>'+esc(policy.title)+'</b><p>'+
            esc(policy.candidates.length+' · '+F('vacation_annual'))+'</p>'+
            (policy.limited||!policy.homes_valid?'<p class="error">'+esc(F(policy.limited?'family_overlay_limit':'vacation_requirements'))+'</p>':'')+
            (policy.candidates.length?'<button data-annual-policy="'+i+'">'+esc(F('preview'))+'</button> ':'')+
            '<button data-archive-annual-policy="'+i+'" data-requires-server>'+esc(F('Archiver'))+'</button></article>').join('');
    element.querySelectorAll('[data-annual-policy]').forEach(button=>button.onclick=()=>{
        const policy=policies[Number(button.dataset.annualPolicy)];
        if(live()&&policy)annualVacationEditor(policy.candidates,homes,childId,element,policy);
    });
    element.querySelectorAll('[data-archive-annual-policy]').forEach(button=>button.onclick=async()=>{
        const policy=policies[Number(button.dataset.archiveAnnualPolicy)];
        if(!policy||!live()||!await confirmAction(button,F('Archiver cet élément ? L’historique est conservé.'),F('Archiver'),true)||!live())return;
        button.disabled=true;
        try{await fam('/vacation-policies/'+policy.id+'/archive','PATCH',{revision:policy.revision});if(live())await render();}
        catch(error){if(live())toast(error.message)}
        finally{button.disabled=false;AdminConnection.apply();}
    });
    AdminConnection.apply();
}
