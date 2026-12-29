'use strict';
// Extended tools; all mutations go through authenticated same-origin API.
const F=k=>tr(k), fam=(p,m='GET',b)=>api('/family'+p,m,b), rem=(p,m='GET',b)=>api('/reminders'+p,m,b);
let extViewEpoch=0;
let extChild=null,extSection='tomorrow',extOptions={},extEvents=[],extTasks=[],extHomes=[],offlineMode=false;
const OFF='kot-offline-v2';
const OFFLINE_TTL=24*60*60*1000;
let offlineSelectedDay='';

function sendNative(payload){
    if(window.KotNative?.postMessage)window.KotNative.postMessage(JSON.stringify(payload));
    else window.webkit?.messageHandlers?.kot?.postMessage(payload);
}

function clearLegacyOffline(){
    try{localStorage.removeItem(OFF);localStorage.removeItem('kot-offline-v1')}catch{}
}

function clearOffline(){clearLegacyOffline();OfflineWindow.clear();offlineMode=false;}

// Legacy snapshots are read-only recovery data. Never create a new copy or
// discard unsent operations just because their display window has expired.
function readLegacyRecovery(strict=true){
    if(strict&&localStorage.getItem('kot-offline-v1')!==null)throw Error('Unknown legacy cache');
    const raw=localStorage.getItem(OFF);
    if(raw===null)return null;
    const value=JSON.parse(raw);
    if(!Number.isSafeInteger(value?.user?.id)||value.user.id<1||value.user.role!=='child'||!Array.isArray(value.queue)
        ||!Array.isArray(value.items)||!Array.isArray(value.agenda)||!Array.isArray(value.material))throw Error('Invalid legacy cache');
    return {raw,value};
}
function legacyRecord(){
    try{return OfflineWindow.isLocked()?null:readLegacyRecovery(false);}catch{return null;}
}
function ensureLegacyAccount(user,isPaired){
    const old=legacyRecord()?.value;
    if(old&&(!user||user.role!=='child'||user.id!==old.user.id||!isPaired))clearLegacyOffline();
}
function snapshot(){
    const value=legacyRecord()?.value;
    const age=Date.now()-value?.saved;
    if(value&&(!me||me.role==='child'&&me.id===value.user.id)
        &&age>=0&&age<OFFLINE_TTL*Math.max(1,Math.min(7,Number(value.days)||1)))return value;
    return null;
}
function retireLegacy(user){
    const record=legacyRecord(),saved=OfflineWindow.get();
    if(record&&user?.role==='child'&&record.value.user.id===user.id&&saved?.user.id===user.id
        &&OfflineWindow.fresh(saved.window)&&!record.value.queue.length&&!record.value.legacy_conflicts?.length
        &&localStorage.getItem(OFF)===record.raw)clearLegacyOffline();
}
function checkedLegacyReceipts(batch,result){
    const ids=new Set(batch.map(x=>x.id));
    if(ids.size!==batch.length||!Array.isArray(result)||result.length!==ids.size
        ||result.some(x=>!x||!ids.has(x.id)||!['applied','conflict'].includes(x.status))
        ||new Set(result.map(x=>x.id)).size!==ids.size)throw Error('Invalid legacy sync response');
    return new Map(result.map(x=>[x.id,x.status]));
}

function offlineView(){
    if(offlineWindowView())return;
    const view=snapshot();
    if(!view){
        const recovery=legacyRecord()?.value;
        if(recovery&&(recovery.queue.length||recovery.legacy_conflicts?.length)){
            offlineMode=true;me=recovery.user;$('#header').hidden=true;sendNative({type:'clear'});
            const label=OFFLINE_WINDOW_NOTICE[language]||OFFLINE_WINDOW_NOTICE.en;
            main.innerHTML=hero('KidOnTrack',F('offline'),label.expired)+
                '<section class="card"><p>'+recovery.queue.length+' '+esc(F('pending_sync'))+'</p>'+
                '<div class="actions"><button id="off-reconnect">'+esc(F('reconnect'))+'</button><button class="secondary" id="off-clear">'+esc(F('clear_local'))+'</button></div></section>'+
                conflictMarkup(recovery.legacy_conflicts||[],label,false,true);
            $('#off-reconnect').onclick=()=>location.reload();
            $('#off-clear').onclick=async e=>{if(await confirmLocalClear(e.currentTarget)){resetSession();loginView()}};
            return;
        }
        sendNative({type:'clear'});me=null;paired=false;offlineMode=false;AdminConnection.reset();loginView();return
    }
    offlineMode=true;
    me=view.user;
    today=view.day;
    const civil=new Intl.DateTimeFormat('en-CA',{timeZone:view.timezone||'Europe/Brussels',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(new Date());
    const parts=Object.fromEntries(civil.map(x=>[x.type,x.value]));
    const liveDay=parts.year+'-'+parts.month+'-'+parts.day;
    const dates=Array.from({length:Math.max(2,Math.min(8,(Number(view.days)||1)+1))},(_,i)=>dayPlus(view.day,i));
    const selected=dates.includes(offlineSelectedDay)?offlineSelectedDay:dayPlus(view.day,1);
    const selectedAgenda=view.agenda.filter(e=>e.day===selected);
    const selectedMaterial=view.materialByDay?.[selected]||(selected===dayPlus(view.day,1)?view.material:[]);
    $('#header').hidden=true;
    main.innerHTML=hero('KidOnTrack',F('offline'),F('offline_warning'),liveDay===view.day?weatherMarkup(view.weather,true):'')+
        `<section class="card"><h2>${tr('Aujourd’hui')}</h2><p>${esc(fmt(view.day))} · ${view.queue.length} ${F('pending_sync')}</p>
            <p class="muted">${F('offline_tasks_readonly')}</p>${view.items.map(item=>{
                const op=view.queue.find(change=>change.occurrence===item.id);
                return `<label class="task row"><input type="checkbox" data-off="${item.id}"
                    ${(op?.completed??Boolean(item.completed_at))?'checked':''}
                    disabled>
                    <span class="grow">${taskPeriod(item)}<span class="offline-title">${esc(taskTitle(item))}</span></span><span>${esc(item.due_time||'')}</span></label>`;
            }).join('')}
            <div class="actions"><button id="off-reconnect">${F('reconnect')}</button>
            <button class="secondary" id="off-clear">${F('clear_local')}</button></div></section>
         <section class="card"><h2>${tr('Agenda')}</h2><label for="off-day">${F('offline_choose_day')}</label><select id="off-day">${dates.map(d=>`<option value="${esc(d)}" ${d===selected?'selected':''}>${esc(fmt(d))}</option>`).join('')}</select>${selectedAgenda.length?selectedAgenda.map(event=>
            `<p><strong>${esc(event.title)}</strong><br><span class="muted">${esc(fmt(event.day))}
                · ${esc(planClock(event.start))}–${esc(planClock(event.end))}</span></p>`).join(''):
            `<p class="muted">${F('no_events')}</p>`}</section>
         <section class="card"><h2>${F('material')} · ${esc(fmt(selected))}</h2>${selectedMaterial.length?
            `<ul>${selectedMaterial.map(item=>`<li>${esc(item)}</li>`).join('')}</ul>`:
            `<p class="muted">${F('offline_no_equipment')}</p>`}</section>`;
    if(view.legacy_conflicts?.length)main.insertAdjacentHTML('beforeend',conflictMarkup(view.legacy_conflicts,OFFLINE_WINDOW_NOTICE[language]||OFFLINE_WINDOW_NOTICE.en,false,true));
    $('#off-day').onchange=e=>{offlineSelectedDay=e.target.value;offlineView()};
    $('#off-reconnect').onclick=()=>location.reload();
    $('#off-clear').onclick=async e=>{if(await confirmLocalClear(e.currentTarget)){resetSession();loginView()}};
}

let legacySyncing=false;
async function syncOffline(){
    const user=me, generation=apiGeneration();
    if(legacySyncing||!user||user.role!=='child'||!paired)return;
    legacySyncing=true;
    try{
        let record=legacyRecord();
        if(!record||record.value.user.id!==user.id)return;
        // A bounded batch with exact receipts. A truncated/invalid response or
        // a competing tab's write leaves the original operations for retry.
        for(let n=0;n<10&&record.value.queue.length;n++){
            const batch=record.value.queue.slice(0,100);
            const result=await fam('/offline/sync','POST',{ops:batch});
            const receipts=checkedLegacyReceipts(batch,result);
            if(me!==user||!paired||OfflineWindow.isLocked()||apiGeneration()!==generation||localStorage.getItem(OFF)!==record.raw)return;
            const conflicts=batch.filter(op=>receipts.get(op.id)==='conflict').map(op=>({
                id:op.id,day:record.value.day,completed:op.completed,title:record.value.items.find(x=>x.id===op.occurrence)?.title||String(op.occurrence)
            }));
            const next={...record.value,queue:record.value.queue.filter(op=>!receipts.has(op.id)),
                legacy_conflicts:[...(record.value.legacy_conflicts||[]),...conflicts]};
            // setItem throws on storage failure; no receipt is discarded.
            localStorage.setItem(OFF,JSON.stringify(next));
            record=legacyRecord();
            if(!record||record.value.user.id!==user.id)return;
        }
        retireLegacy(user);
    }finally{legacySyncing=false;}
}
function legacyNotice(){
    const value=legacyRecord()?.value;
    if(!me||me.role!=='child'||!paired||value?.user.id!==me.id)return '';
    const label=OFFLINE_WINDOW_NOTICE[language]||OFFLINE_WINDOW_NOTICE.en;
    const conflicts=value.legacy_conflicts||[];
    return (value.queue.length?'<section class="card"><p>'+value.queue.length+' '+esc(F('pending_sync'))+'</p></section>':'')+
        conflictMarkup(conflicts,label,true,true);
}
function resolveLegacyConflict(id){
    const record=legacyRecord();
    if(!record||!me||me.role!=='child'||!paired||record.value.user.id!==me.id)return;
    if(localStorage.getItem(OFF)!==record.raw)return;
    if(!(record.value.legacy_conflicts||[]).some(x=>x.id===id))return;
    localStorage.setItem(OFF,JSON.stringify({...record.value,legacy_conflicts:record.value.legacy_conflicts.filter(x=>x.id!==id)}));
    retireLegacy(me);
}

function applyOptions(v){extOptions=v;document.documentElement.dataset.palette=v.palette||'mint';document.documentElement.classList.toggle('large-text',!!v.large_text);document.documentElement.classList.toggle('no-animations',!v.animations);}
async function loadOptions(){
    const user=me;
    try{
        const options=await fam('/options');if(me!==user)return;
        applyOptions(options);await syncOffline();if(me!==user)return;
        await OfflineWindow.flush(user);
    }catch(e){if(me!==user)return;if(e.network&&(OfflineWindow.get()||snapshot()))offlineView();}
    // Initial offline readiness is essential, not a side effect of the optional
    // agenda summary. The existing refresh guard preserves pending operations.
    if(me===user&&!offlineMode&&user?.role==='child'&&paired)void OfflineWindow.refresh(user);
}
function soundDone(){if(!extOptions.sound)return;try{const c=new (window.AudioContext||window.webkitAudioContext)(),o=c.createOscillator(),g=c.createGain();o.connect(g);g.connect(c.destination);o.frequency.setValueAtTime(660,c.currentTime);o.frequency.setValueAtTime(880,c.currentTime+.09);g.gain.setValueAtTime(.055,c.currentTime);g.gain.exponentialRampToValueAtTime(.001,c.currentTime+.22);o.start();o.stop(c.currentTime+.25);o.onended=()=>c.close()}catch{}}
async function setupPush(){
    if(window.__kotNativeVerifiedShell||!window.isSecureContext||!('PushManager' in window)||!('Notification' in window)||!('serviceWorker' in navigator)){
        throw Error(F('push_unsupported'));
    }
    const registration=await navigator.serviceWorker.getRegistration();
    if(!registration?.active)throw Error(F('push_unsupported'));
    if(await Notification.requestPermission()!=='granted')throw Error(F('push_denied'));
    const quiet_start=$('#quiet-start').value||null;
    const quiet_end=$('#quiet-end').value||null;
    if(Boolean(quiet_start)!==Boolean(quiet_end))throw Error(F('push_quiet_pair'));
    const {publicKey}=await rem('/key');
    const key=Uint8Array.from(atob(publicKey.replace(/-/g,'+').replace(/_/g,'/')+'='.repeat((4-publicKey.length%4)%4)),c=>c.charCodeAt(0));
    let sub=await registration.pushManager.getSubscription();
    if(sub){
        const previous=new Uint8Array(sub.options.applicationServerKey||[]);
        if(previous.length!==key.length||previous.some((value,i)=>value!==key[i])){
            await sub.unsubscribe();
            sub=null;
        }
    }
    sub ||= await registration.pushManager.subscribe({userVisibleOnly:true,applicationServerKey:key});
    const {endpoint,keys}=sub.toJSON();
    await rem('/subscription','PUT',{
        endpoint,keys,quiet_start,quiet_end,timezone:Intl.DateTimeFormat().resolvedOptions().timeZone||'Europe/Brussels'
    });
    toast(F('saved'));
}

async function disablePush(){
    const registration=await navigator.serviceWorker.getRegistration();
    const sub=await registration?.pushManager.getSubscription();
    await rem('/subscription','DELETE');
    if(sub)await sub.unsubscribe();
    toast(F('saved'));
}

async function recentReminders(){
    const [subscription,recent]=await Promise.all([rem('/subscription'),rem('/recent')]);
    $('#quiet-start').value=subscription?.quiet_start?.slice(0,5)||'';
    $('#quiet-end').value=subscription?.quiet_end?.slice(0,5)||'';
    const list=$('#recent-reminders');
    if(!recent.length)return;
    list.innerHTML=`<h3>${F('recent_reminders')}</h3>${recent.map(job=>
        `<div class="row task"><span class="grow">${esc(new Date(job.due).toLocaleString(language))}</span>
        ${[5,10,15].map(minutes=>`<button data-snooze="${job.id}" data-delay="${minutes}" class="secondary">
          ${esc(F('snooze_minutes').replace('{minutes}',minutes))}</button>`).join('')}</div>`).join('')}`;
    list.querySelectorAll('[data-snooze]').forEach(button=>button.onclick=async()=>{
        try{
            await rem('/snooze/'+button.dataset.snooze,'POST',{minutes:Number(button.dataset.delay)});
            button.closest('.task').remove();
            toast(F('queued'));
        }catch(error){toast(error.message)}
    });
}
const extButton=(id,label)=>`<button class="secondary" id="${id}">${esc(F(label))}</button>`;
const extText=(name,val='',type='text',extra='')=>field(name,F(name),input(name,val,type,extra),true);
const extSelect=(name,values,value)=>field(name,F(name),select(name,values,value));
const extLines=(name,val='')=>field(name,F(name),`<textarea id="f-${name}" name="${name}" rows="4">${esc(val)}</textarea>`,true);
const lines=v=>v.split(/\n|,/).map(x=>x.trim()).filter(Boolean);
function chooseReminder(child,events,tasks){
    const choices=[...events.filter(e=>!['holiday','public_holiday'].includes(e.kind)).map(e=>['e'+e.id,F(e.kind)+' · '+e.title]),
        ...tasks.filter(t=>t.active&&t.user_ids?.includes(child)&&t.due_time).map(t=>['t'+t.id,F('Tâches')+' · '+t.title+' · '+t.due_time])];
    const label=F('activity')+' / '+F('Tâches');
    showForm(F('new_rule'),field('source',label,select('source',[['','—'],...choices],''),true)+
        '<small class="full muted">'+esc(F('Tâches')+' · '+F('Heure limite'))+'</small>'+
        extSelect('anchor',[],'')+extText('minutes',10,'number','min="0" max="10080" required')+
        check('notify_parent',F('notify_parent'),false),f=>{
            const x=s(f,'source');
            return rem('/rules','POST',{child_id:child,event_id:x.startsWith('e')?Number(x.slice(1)):null,
                task_id:x.startsWith('t')?Number(x.slice(1)):null,anchor:s(f,'anchor'),
                minutes:Number(s(f,'minutes')),notify_parent:on(f,'notify_parent')});
        });
    const {source,anchor}=$('#editor').elements;
    source.required=true;
    source.onchange=()=>{
        const options=source.value.startsWith('t')?['due']:['preparation','departure','start'];
        anchor.parentElement.hidden=!source.value;
        anchor.replaceChildren(...options.map(k=>new Option(F(k==='preparation'?'prep_label':k==='start'?'start_time':k),k)));
    };
    source.onchange();
}
function homeMinutes(homes,o){
    return homes.map(h=>'<fieldset class="full"><legend>'+esc(h.name)+'</legend><div class="stay-times">'+
        ['travel','preparation'].map(k=>field(k+h.id,F(k),input(k+h.id,o[k+'_by_home'][h.id]??'','number','min="0" max="1440"'))).join('')+
        '</div></fieldset>').join('');
}
function readHomeMinutes(form,homes,key){
    return Object.fromEntries(homes.filter(h=>s(form,key+h.id)!=='').map(h=>[h.id,Number(s(form,key+h.id))]));
}
function iconPicker(selected){
    const icons=new Map([...catalog.tasks,...catalog.courses].filter(k=>k.svg).map(k=>[k.svg,itemLabel(k)]));
    if(!icons.has(selected))icons.set(selected,F('Catalogue'));
    return '<fieldset class="full"><legend>'+esc(F('Catalogue'))+'</legend><div class="art-picker">'+
        [...icons].map(([key,title])=>'<label title="'+esc(title)+'"><input type="radio" name="svg" aria-label="'+
            esc(title)+'" value="'+esc(key)+'" '+(key===selected?'checked':'')+'>'+iconArt({svg:key})+'</label>').join('')+'</div></fieldset>';
}
function avatarPicker(selected){
    const options={person:'👤',cat:'🐱',dog:'🐶',futbol:'⚽',music:'🎵',book:'📖',bicycle:'🚲',brain:'🧠',seedling:'🌱',palette:'🎨'};
    return '<fieldset><legend>'+esc(F('avatar'))+'</legend><div class="art-picker">'+Object.entries(options)
        .map(([key,emoji])=>'<label><input type="radio" name="avatar" aria-label="'+emoji+'" value="'+key+'" '+(key===selected?'checked':'')+'>'+
            iconArt({svg:key})+'</label>').join('')+'</div></fieldset>';
}
function renderHistory(rows,homes){
    return rows.map(row=>{
        let item;
        try{item=JSON.parse(row.data);}catch{item=null;}
        const name=item?.repeat&&row.entity==='custody'?ruleLabel(item,homes):item?.title||F('Agenda');
        return '<article class="note"><b>'+esc(name)+'</b><p>'+esc(new Date(row.changed).toLocaleString(language))+
            ' · '+esc(F(row.action==='delete'?'Supprimer':'Modifier'))+'</p></article>';
    }).join('')||esc(F('series_history_empty'));
}

async function applyPackingBatch(template,element){
    const owner=me?.id;
    const targets=await fam('/packing-targets?days=31');
    if(!element.isConnected||me?.id!==owner||me.role!=='parent'||me.scoped)return;
    if(!targets.length){toast(F('no_events'));return;}
    const path='/packing-templates/'+template.id+'/batch';
    showForm(F('apply_template')+' · '+template.name,
        '<p class="full">'+esc(F('packing_batch_help'))+'</p>'+
        '<fieldset class="full checks"><legend>'+esc(F('event_id'))+'</legend>'+
        targets.map(e=>check('pack-target-'+e.event_id,e.child_name+' · '+planClock(e.start)+' · '+e.title,false)).join('')+'</fieldset>',
        async form=>{
            const editor=$('#editor');
            const event_ids=targets.filter(e=>on(form,'pack-target-'+e.event_id)).map(e=>e.event_id);
            if(!event_ids.length||event_ids.length>20)throw Error(F('Vérifie les champs du formulaire.'));
            const result=await fam(path,'POST',{event_ids});
            if(!modal.open||$('#editor')!==editor||me?.id!==owner)return false;
            showForm(F('preview')+' · '+template.name,
                '<p class="full">'+esc(F('packing_batch_help'))+'</p>'+
                result.targets.map(e=>'<article class="note full"><b>'+esc(e.child_name+' · '+e.title)+'</b><p>'+
                    esc(planClock(e.start))+' · '+(e.added.length?'+ '+esc(e.added.join(', ')):esc(F('none')))+'</p></article>').join(''),
                ()=>fam(path,'POST',{event_ids,confirm:true,revision:result.revision}));
            return false;
        });
    $('#editor button[type="submit"]').textContent=F('preview');
}

function transferClock(at,timeZone){
    return new Intl.DateTimeFormat(language,{timeZone,year:'numeric',month:'short',day:'numeric',hour:'2-digit',minute:'2-digit',timeZoneName:'short'}).format(new Date(at));
}
function selectedTransferKeys(rows,form){
    const keys=rows.filter(row=>form.has('transfer-'+row.key)).map(row=>row.key);
    if(!keys.length||keys.length>20||new Set(keys).size!==keys.length||keys.some(key=>!/^[a-f0-9]{64}$/.test(key)))
        throw Error(F('Vérifie les champs du formulaire.'));
    return keys;
}
function transferTitle(row,timeZone){
    return (row.child_name?row.child_name+' · ':'')+transferClock(row.at,timeZone)+' · '+row.from_name+' → '+row.to_name;
}
function eventOccurrenceKey(row){
    const day=row?.day,id=row?.event_id;
    if(!Number.isSafeInteger(id)||id<1||typeof day!=='string'||!/^\d{4}-\d{2}-\d{2}$/.test(day)||
        day<'1900-01-01'||day>'2200-12-31'||!Number.isFinite(Date.parse(day))||new Date(day).toISOString().slice(0,10)!==day)
        throw Error(F('Vérifie les champs du formulaire.'));
    return 'event-'+id+':'+day;
}
function selectedEventOccurrences(rows,form){
    const selected=rows.filter(row=>form.has(eventOccurrenceKey(row)));
    if(!selected.length||selected.length>20||new Set(selected.map(eventOccurrenceKey)).size!==selected.length)
        throw Error(F('Vérifie les champs du formulaire.'));
    return selected.map(row=>({event_id:row.event_id,day:row.day}));
}
function eventChecklistTitle(row,timeZone){
    return (row.child_name?row.child_name+' · ':'')+transferClock(row.at,timeZone)+' · '+row.title;
}
async function applyTransferModel(model,element,eventMode=false){
    const owner=me,kids=users.filter(x=>x.active&&x.role==='child');
    const live=()=>element.isConnected&&me===owner&&me.role==='parent'&&!me.scoped;
    if(!live()||!kids.length)return;
    const path=eventMode?'/event-checklists':'/transfer-checklists';
    const heading=eventMode?'event_checklists':'transfer_checklists';
    const help=eventMode?'event_checklist_review':'transfer_review_help';
    const title=eventMode?eventChecklistTitle:transferTitle;
    showForm(F(heading)+' · '+model.name,
        '<p class="full muted">'+esc(F(help))+'</p><fieldset class="full checks"><legend>'+esc(F('Filtrer par enfant'))+'</legend>'+
        kids.map(k=>check('transfer-child-'+k.id,k.name,k.id===extChild)).join('')+'</fieldset>',
        async form=>{
            const editor=$('#editor'),child_ids=kids.filter(k=>form.has('transfer-child-'+k.id)).map(k=>k.id);
            if(!child_ids.length||child_ids.length>20)throw Error(F('Vérifie les champs du formulaire.'));
            const body={model_id:model.id,child_ids,...(eventMode?{include_recurring:true}:{days:31})};
            const data=await fam(path+'/candidates','POST',body);
            if(!live()||!modal.open||$('#editor')!==editor)return false;
            const rows=eventMode?data.events:data.transfers;
            if(!rows.length){toast(F('no_events'));return false;}
            showForm(F(heading)+' · '+data.model.name,
                '<p class="full muted">'+esc(F(help))+'</p><fieldset class="full checks"><legend>'+esc(F(heading))+'</legend>'+
                rows.map(row=>check(eventMode?eventOccurrenceKey(row):'transfer-'+row.key,title(row,data.family_timezone),false)).join('')+'</fieldset>',
                async next=>{
                    const editor=$('#editor');
                    const selection=eventMode?{occurrences:selectedEventOccurrences(rows,next)}:{transfers:selectedTransferKeys(rows,next)};
                    const review=await fam(path+'/review','POST',{...body,...selection});
                    if(!live()||!modal.open||$('#editor')!==editor)return false;
                    showForm(F('preview')+' · '+review.model.name,
                        '<p class="full muted">'+esc(F('transfer_online_only'))+'</p><ul class="full">'+
                        review.model.lines.map(line=>'<li>'+esc(line.quantity+' × '+line.name+(line.category?' · '+line.category:'')+' · #'+line.material_id)+'</li>').join('')+'</ul>'+
                        (eventMode?review.events:review.transfers).map(row=>'<p class="note full">'+esc(title(row,review.family_timezone))+'</p>').join(''),
                        ()=>fam(path+'/review','POST',{...body,...selection,confirm:true,revision:review.revision}));
                    return false;
                });
            $('#editor button[type="submit"]').textContent=F('preview');
            return false;
        });
    $('#editor button[type="submit"]').textContent=F('preview');
}
function checklistHistoryPage(data,before=null){
    if(!data||!Number.isSafeInteger(data.revision)||data.revision<1||!Array.isArray(data.entries)||data.entries.length>20||
        typeof data.created!=='string'||!Number.isFinite(Date.parse(data.created)))
        throw Error(F('Erreur'));
    let previous=before??data.revision+1;
    for(const entry of data.entries){
        if(!entry||!Number.isSafeInteger(entry.revision)||entry.revision<2||entry.revision>=previous||entry.revision>data.revision||
            typeof entry.changed!=='string'||!Number.isFinite(Date.parse(entry.changed))||!['check','uncheck','cancel'].includes(entry.action))
            throw Error(F('Erreur'));
        if(entry.action!=='cancel'&&(!Number.isSafeInteger(entry.material_id)||entry.material_id<1||typeof entry.name!=='string'||
            !Number.isSafeInteger(entry.quantity)||entry.quantity<1||entry.quantity>999))
            throw Error(F('Erreur'));
        previous=entry.revision;
    }
    if(data.before_revision!==null&&(data.entries.length!==20||data.before_revision!==previous))
        throw Error(F('Erreur'));
    return data;
}
function attachChecklistHistory(details,path,row,live){
    const slot=details.querySelector('[data-checklist-log]');
    let epoch=0;
    async function load(before=null){
        const generation=++epoch;
        slot.textContent=F('calendar_loading');
        try{
            const query=new URLSearchParams({limit:'20'});
            if(before!==null)query.set('before_revision',String(before));
            const page=checklistHistoryPage(await fam(path+'/'+row.id+'/history?'+query),before);
            if(!live()||!details.isConnected||!details.open||generation!==epoch)return;
            const clock=value=>transferClock(value,row.family_timezone);
            slot.innerHTML='<ul>'+page.entries.map(entry=>'<li><small>'+esc(clock(entry.changed)+' · #'+entry.revision)+'</small> '+
                (entry.action==='cancel'?esc(F('occ_cancelled')):
                    '<label><input type="checkbox" disabled '+(entry.action==='check'?'checked':'')+'> '+esc(entry.quantity+' × '+entry.name+' · #'+entry.material_id)+'</label>')+'</li>').join('')+
                (page.before_revision===null?'<li>'+esc(clock(page.created)+' · #1 · '+F('history_create'))+'</li>':'')+'</ul>'+
                (before!==null?'<button type="button" class="secondary" data-checklist-latest>'+esc(F('history_log')+' ↑')+'</button> ':'')+
                (page.before_revision!==null?'<button type="button" class="secondary" data-checklist-older>'+esc(F('Historique')+' ‹ #'+page.before_revision)+'</button>':'');
            const older=slot.querySelector('[data-checklist-older]'),latest=slot.querySelector('[data-checklist-latest]');
            if(older)older.onclick=()=>load(page.before_revision);
            if(latest)latest.onclick=()=>load();
        }catch(error){if(live()&&details.isConnected&&details.open&&generation===epoch)slot.textContent=error.message;}
    }
    details.ontoggle=()=>{
        if(details.open)void load();
        else {epoch++;slot.textContent='';}
    };
}
function checklistListPage(page,after=null){
    if(!page||!Array.isArray(page.items)||page.items.length>20||
        (page.after_id!==null&&(!Number.isSafeInteger(page.after_id)||page.after_id<1||page.items.length!==20||
        page.after_id!==page.items[page.items.length-1]?.id||page.after_id===after)))
        throw Error(F('Erreur'));
    const ids=new Set();
    for(const row of page.items){
        if(!row||!Number.isSafeInteger(row.id)||row.id<1||row.id===after||ids.has(row.id)||!Array.isArray(row.lines)||row.lines.length>80)
            throw Error(F('Erreur'));
        ids.add(row.id);
    }
    return page;
}
async function renderTransferLists(element,childId,isParent,eventMode,viewLive,refreshSummary){
    if(!element||!me||me.scoped||!viewLive())return;
    const owner=me,live=()=>viewLive()&&element.isConnected&&me===owner&&Number(extChild)===Number(childId);
    const path=eventMode?'/event-checklists':'/transfer-checklists';
    const heading=eventMode?'event_checklists':'transfer_checklists';
    const title=eventMode?eventChecklistTitle:transferTitle;
    let history=false,loading=false,mutating=false,after=null,rangeDay=today;
    const usable=node=>live()&&!loading&&!mutating&&element.contains(node);
    const draw=async()=>{
        if(loading||mutating||!live())return;
        loading=true;
        const old=element.querySelectorAll('button,input');old.forEach(x=>x.disabled=true);
        try{
            if(rangeDay!==today){rangeDay=today;after=null;}
            const query=new URLSearchParams({child_id:String(childId),first:history?dayPlus(rangeDay,-30):rangeDay,last:history?rangeDay:dayPlus(rangeDay,30),limit:'20'});
            if(after!==null)query.set('after_id',String(after));
            const page=checklistListPage(await fam(path+'/page?'+query),after),rows=page.items;
            if(!live())return;
            element.innerHTML='<h3>'+esc(F(heading))+'</h3>'+(eventMode?'<p class="muted">'+esc(F('transfer_online_only'))+'</p>':'')+
                '<button type="button" class="secondary" data-checklist-history>'+esc(F(history?(eventMode?'event_checklists_upcoming':'transfer_upcoming'):'Historique'))+'</button>'+
                (rows.length?rows.map(row=>{
                    const editable=!isParent&&row.editable;
                    const count=row.lines.filter(x=>x.checked).length;
                    return '<article class="note"><h4>'+esc(row.model_name)+'</h4><p>'+esc(title(row,row.family_timezone))+'</p>'+
                        (row.status==='conflict'?'<p class="error">'+esc(F('transfer_stale'))+'</p>':row.cancelled?'<p>'+esc(F('occ_cancelled'))+'</p>':row.status==='past'?'<p>'+esc(F('Historique'))+'</p>':'')+
                        '<p>'+esc(F('Progression'))+' '+count+' / '+row.lines.length+'</p>'+
                        '<progress aria-label="'+esc(F('Progression'))+'" value="'+count+'" max="'+row.lines.length+'"></progress>'+
                        row.lines.map(line=>'<label class="plan-pack"><input type="checkbox" data-transfer-check="'+row.id+':'+line.material_id+'" '+(line.checked?'checked':'')+' '+(editable?'':'disabled')+'> '+
                            esc(line.quantity+' × '+line.name+(line.category?' · '+line.category:''))+'</label>').join('')+
                        (isParent&&(eventMode?row.can_cancel:!row.cancelled&&row.status!=='past')?'<button type="button" class="secondary" data-requires-server data-transfer-cancel="'+row.id+'">'+esc(F('Archiver'))+'</button>':'')+
                        '<details data-checklist-log-id="'+row.id+'"><summary>'+esc(F('history_log'))+'</summary><div data-checklist-log></div></details></article>';
                }).join(''):'<p>'+esc(F('no_events'))+'</p>')+
                (after!==null?'<button type="button" class="secondary" data-checklist-first aria-label="'+esc(F('checklist_first_page'))+'">'+esc(F('checklist_first_page'))+'</button> ':'')+
                (page.after_id!==null?'<button type="button" class="secondary" data-checklist-next aria-label="'+esc(F('checklist_next_page'))+'">'+esc(F('checklist_next_page'))+'</button>':'');
            const toggle=element.querySelector('[data-checklist-history]');
            toggle.onclick=()=>{if(!usable(toggle))return;history=!history;after=null;rangeDay=today;void draw()};
            const first=element.querySelector('[data-checklist-first]'),next=element.querySelector('[data-checklist-next]');
            if(first)first.onclick=()=>{if(!usable(first))return;after=null;void draw()};
            if(next)next.onclick=()=>{if(!usable(next))return;after=page.after_id;void draw()};
            element.querySelectorAll('[data-checklist-log-id]').forEach(details=>{
                const row=rows.find(x=>x.id===Number(details.dataset.checklistLogId));
                if(row)attachChecklistHistory(details,path,row,live);
            });
            element.querySelectorAll('[data-transfer-check]').forEach(box=>box.onchange=async()=>{
                const [id,material_id]=box.dataset.transferCheck.split(':').map(Number),row=rows.find(x=>x.id===id);
                const line=row?.lines.find(x=>x.material_id===material_id);
                if(!usable(box)||!row?.editable||isParent||!line){if(line&&!mutating)box.checked=line.checked;return;}
                mutating=true;
                element.querySelectorAll('button,input').forEach(x=>x.disabled=true);
                try{await fam(path+'/'+id+'/check','PUT',{material_id,revision:row.revision,checked:box.checked});}
                catch(error){if(live())toast(error.message);}
                finally{mutating=false;if(live()){await draw();if(refreshSummary)void refreshSummary();}}
            });
            element.querySelectorAll('[data-transfer-cancel]').forEach(button=>button.onclick=async()=>{
                const row=rows.find(x=>x.id===Number(button.dataset.transferCancel));
                if(!usable(button)||!isParent||!row||!await confirmAction(button,F('Archiver cet élément ? L’historique est conservé.'),F('Archiver'),true)||!usable(button))return;
                mutating=true;
                element.querySelectorAll('button,input').forEach(x=>x.disabled=true);
                try{await fam(path+'/'+row.id+'/cancel','POST',{revision:row.revision});}
                catch(error){if(live())toast(error.message);}
                finally{mutating=false;if(live()){await draw();if(refreshSummary)void refreshSummary();}}
            });
        }catch(error){if(live()){if(error.status===404)element.hidden=true;else element.textContent=error.message;}}
        finally{loading=false;AdminConnection.apply();}
    };
    await draw();
}

// Structured drafts remain separate from the legacy name-keyed event picker.
function structuredPackingLines(selected,form){
    if(!selected.size||selected.size>80)throw Error(F('Vérifie les champs du formulaire.'));
    const lines=[];
    for(const [id,item] of selected){
        const raw=form.get('structured-qty-'+id);
        if(!item||item.archived||typeof raw!=='string'||!/^[1-9][0-9]{0,2}$/.test(raw))
            throw Error(F('Vérifie les champs du formulaire.'));
        lines.push({material_id:id,material_revision:item.revision,quantity:Number(raw)});
    }
    return lines;
}
function structuredArchivePage(data,after=0){
    if(!data||!Array.isArray(data.items)||data.items.length>20)throw Error(F('Erreur'));
    let prior=after;
    for(const item of data.items){
        if(!item||!Number.isSafeInteger(item.id)||item.id<=prior||item.archived!==true||
            !Number.isSafeInteger(item.revision)||item.revision<1||typeof item.name!=='string')throw Error(F('Erreur'));
        prior=item.id;
    }
    if(data.after_id!==null&&(data.items.length!==20||data.after_id!==prior))throw Error(F('Erreur'));
    return data;
}
function attachStructuredArchive(details,kind,live,materialLabel,archiveButton){
    const path='/structured-packing/'+kind,slot=details.querySelector('[data-archive-page]');
    let epoch=0;
    async function draw(after=0){
        const generation=++epoch;
        slot.textContent=F('calendar_loading');
        try{
            const page=structuredArchivePage(await fam(path+'/archived?'+new URLSearchParams({after_id:String(after),limit:'20'})),after);
            if(!live()||!details.open||!details.isConnected||generation!==epoch)return;
            slot.innerHTML=(page.items.length?page.items.map(item=>
                '<div class="note"><b>'+esc(kind==='materials'?materialLabel(item):item.name+' · '+item.item_count)+'</b> '+
                archiveButton(kind,item)+(kind==='models'?' <button type="button" class="secondary" data-archive-preview="'+item.id+'">'+esc(F('preview'))+'</button><div data-archive-detail="'+item.id+'"></div>':'')+'</div>').join(''):
                '<p>'+esc(F('no_events'))+'</p>')+
                (after?'<button type="button" class="secondary" data-archive-first>'+esc(F('checklist_first_page'))+'</button> ':'')+
                (page.after_id!==null?'<button type="button" class="secondary" data-archive-next>'+esc(F('checklist_next_page'))+'</button>':'');
            const first=slot.querySelector('[data-archive-first]'),next=slot.querySelector('[data-archive-next]');
            if(first)first.onclick=()=>draw();
            if(next)next.onclick=()=>draw(page.after_id);
            slot.querySelectorAll('[data-structured-archive]').forEach(button=>button.onclick=async()=>{
                const item=page.items.find(x=>x.id===Number(button.dataset.structuredArchive.split(':')[1]));
                if(!live()||!details.open||generation!==epoch||!item||!await confirmAction(button,F('material_restore')+' · '+item.name,F('material_restore')))return;
                button.disabled=true;button.dataset.adminSaving='1';
                try{await fam(path+'/'+item.id+'/archive','PATCH',{revision:item.revision,archived:false});if(live())await render();}
                catch(error){if(live()&&generation===epoch)toast(error.message);}
                finally{delete button.dataset.adminSaving;button.disabled=false;AdminConnection.apply();}
            });
            slot.querySelectorAll('[data-archive-preview]').forEach(button=>button.onclick=async()=>{
                const id=Number(button.dataset.archivePreview),target=slot.querySelector('[data-archive-detail="'+id+'"]');
                if(!live()||!details.open||generation!==epoch)return;
                if(target.textContent){target.textContent='';return;}
                button.disabled=true;
                try{
                    const model=await fam(path+'/'+id);
                    if(live()&&details.open&&generation===epoch&&target.isConnected)
                        target.innerHTML='<ul>'+model.lines.map(line=>'<li>'+esc(line.quantity+' × '+line.name+(line.category?' · '+line.category:'')+' · #'+line.material_id)+'</li>').join('')+'</ul>';
                }catch(error){if(live()&&generation===epoch)toast(error.message);}
                finally{button.disabled=false;}
            });
            AdminConnection.apply();
        }catch(error){if(live()&&details.open&&generation===epoch)slot.textContent=error.message;}
    }
    details.ontoggle=()=>{
        if(details.open)void draw();
        else{epoch++;slot.textContent='';}
    };
}
async function editSeriesPacking(event,element){
    const owner=me,epoch=extViewEpoch,child=extChild;
    const live=()=>element.isConnected&&me===owner&&owner?.role==='parent'&&!owner.scoped&&extViewEpoch===epoch&&extChild===child;
    if(!live()||modal.open)return;
    const path='/event-checklists/series/'+event.id+'/rule';
    const [state,models]=await Promise.all([fam(path),fam('/structured-packing/models?active_only=true')]);
    if(!live()||modal.open)return;
    const available=models.filter(model=>!model.archived);
    const current=state.rule;
    const choices=[['',F('none')],...available.map(model=>[model.id,model.name])];
    const currentAvailable=available.some(model=>model.id===current?.model_id);
    if(current&&!currentAvailable)choices.push([String(current.model_id),current.model_name+' · '+F('material_unavailable')]);
    showForm(F('series_packing_rule')+' · '+event.title,
        '<p class="full muted">'+esc(F('series_packing_help'))+'</p>'+
        (current?'<p class="full">'+esc(current.model_name+' · '+F(state.active?'assigned':'series_packing_review_needed'))+'</p>':'')+
        extSelect('structured_packing_models',choices,current?current.model_id:'')+
        extText('series_packing_reminder',current?.reminder_minutes??'','number','min="1" max="1440" step="1"'),
        async form=>{
            if(!live())return false;
            const id=Number(s(form,'structured_packing_models'));
            const model=available.find(x=>x.id===id);
            if(id&&!model)throw Error(F('Vérifie les champs du formulaire.'));
            if(!await confirmAction($('#editor'),F('series_packing_help'),F('Enregistrer'))||!live())return false;
            const raw=s(form,'series_packing_reminder'),minutes=raw===''?null:Number(raw);
            if(minutes!==null&&(!model||!Number.isSafeInteger(minutes)||minutes<1||minutes>1440))throw Error(F('Vérifie les champs du formulaire.'));
            return commitReviewedForm(()=>fam(path,'PUT',{revision:state.revision,model_id:model?.id??null,model_revision:model?.revision??null,reminder_minutes:minutes}));
        });
}
async function renderTransferRules(element,childId,homes){
    const owner=me,epoch=extViewEpoch;
    const live=()=>element.isConnected&&me===owner&&owner?.role==='parent'&&!owner.scoped&&extViewEpoch===epoch&&extChild===childId;
    const [rules,models]=await Promise.all([fam('/transfer-rules?child_id='+childId),fam('/structured-packing/models?active_only=true')]);
    if(!live())return;
    const activeModels=models.filter(x=>!x.archived);
    element.innerHTML='<h3>'+esc(F('transfer_rule'))+'</h3><p class="muted">'+esc(F('transfer_rule_help'))+'</p>'+
        (homes.length>=2?extButton('new-transfer-rule','new_template'):'')+
        rules.map((rule,i)=>'<article class="note"><b>'+esc(rule.from_name+' → '+rule.to_name)+'</b><p>'+
            esc(rule.rule.model_name+' · '+F(rule.active?'assigned':'series_packing_review_needed'))+'</p>'+
            '<button data-edit-transfer-rule="'+i+'">'+esc(F('Modifier'))+'</button> '+
            '<button data-disable-transfer-rule="'+i+'" data-requires-server>'+esc(F('Archiver'))+'</button></article>').join('');
    const editRule=async(source,dest)=>{
        if(!live()||modal.open)return;
        const state=await fam('/transfer-rule?'+new URLSearchParams({child_id:childId,from_home_id:source,to_home_id:dest}));
        if(!live()||modal.open)return;
        const current=state.rule;
        const choices=[['',F('none')],...activeModels.map(model=>[model.id,model.name])];
        if(current&&!activeModels.some(x=>x.id===current.model_id))choices.push([current.model_id,current.model_name+' · '+F('material_unavailable')]);
        showForm(F('transfer_rule'),'<p class="full muted">'+esc(F('transfer_rule_help'))+'</p>'+
            extSelect('structured_packing_models',choices,current?.model_id??'')+
            extText('transfer_rule_reminder',current?.reminder_minutes??'','number','min="1" max="1440" step="1"'),
            form=>{
                if(!live())return false;
                const id=Number(s(form,'structured_packing_models')),model=activeModels.find(x=>x.id===id);
                const raw=s(form,'transfer_rule_reminder'),minutes=raw===''?null:Number(raw);
                if(id&&!model||minutes!==null&&(!model||!Number.isSafeInteger(minutes)||minutes<1||minutes>1440))throw Error(F('Vérifie les champs du formulaire.'));
                return fam('/transfer-rule','PUT',{child_id:childId,from_home_id:source,to_home_id:dest,revision:state.revision,
                    model_id:model?.id??null,model_revision:model?.revision??null,reminder_minutes:minutes});
            });
    };
    const newButton=element.querySelector('#new-transfer-rule');
    if(newButton)newButton.onclick=()=>showForm(F('transfer_rule'),extSelect('home_a',homes.map(h=>[h.id,h.name]),homes[0].id)+
        extSelect('home_b',homes.map(h=>[h.id,h.name]),homes[1].id),form=>{
            const source=Number(s(form,'home_a')),dest=Number(s(form,'home_b'));
            if(source===dest)throw Error(F('Vérifie les champs du formulaire.'));
            if(!live())return false;
            modal.close();return editRule(source,dest).then(()=>false);
        });
    element.querySelectorAll('[data-edit-transfer-rule]').forEach(button=>button.onclick=()=>{
        const rule=rules[Number(button.dataset.editTransferRule)];
        if(rule)editRule(rule.from_home_id,rule.to_home_id).catch(error=>{if(live())toast(error.message)});
    });
    element.querySelectorAll('[data-disable-transfer-rule]').forEach(button=>button.onclick=async()=>{
        const rule=rules[Number(button.dataset.disableTransferRule)];
        if(!rule||!live()||!await confirmAction(button,F('Archiver cet élément ? L’historique est conservé.'),F('Archiver'),true)||!live())return;
        button.disabled=true;
        try{await fam('/transfer-rule','PUT',{child_id:childId,from_home_id:rule.from_home_id,to_home_id:rule.to_home_id,revision:rule.revision});if(live())await render();}
        catch(error){if(live())toast(error.message)}
        finally{button.disabled=false;AdminConnection.apply();}
    });
    AdminConnection.apply();
}
async function renderStructuredPacking(element){
    if(!element||me?.role!=='parent'||me.scoped)return;
    const owner=me,live=()=>element.isConnected&&me===owner&&me.role==='parent'&&!me.scoped;
    const path='/structured-packing';let editEpoch=0;
    try{
        const [materials,models]=await Promise.all([fam(path+'/materials?active_only=true'),fam(path+'/models?active_only=true')]);
        if(!live())return;
        const materialLabel=item=>item.name+(item.category?' · '+item.category:'')+' · '+F('material_usage_'+(item.usage||'individual'))+' · #'+item.id;
        const archiveButton=(kind,item)=>'<button type="button" class="secondary" data-requires-server data-structured-archive="'+kind+':'+item.id+'">'+esc(F(item.archived?'material_restore':'Archiver'))+'</button>';
        element.innerHTML='<h3>'+esc(F('material_catalogue'))+'</h3><p class="muted">'+esc(F('structured_packing_help'))+'</p>'+
            extButton('structured-material-new','new_item')+
            '<details><summary>'+esc(F('material_catalogue'))+' · '+materials.length+'</summary>'+
            materials.map(item=>'<div class="note"><b>'+esc(materialLabel(item))+'</b> '+(item.archived?esc(F('Archivé')):
                '<button type="button" class="secondary" data-structured-edit="'+item.id+'">'+esc(F('Modifier'))+'</button> ')+archiveButton('materials',item)+'</div>').join('')+'</details>'+
            '<details data-structured-archived="materials"><summary>'+esc(F('Archivé')+' · '+F('material_catalogue'))+'</summary><div data-archive-page></div></details>'+
            '<h3>'+esc(F('structured_packing_models'))+'</h3>'+extButton('structured-model-new','new_template')+
            models.map(model=>'<div class="note"><b>'+esc(model.name)+'</b> · '+model.item_count+' '+(model.archived?esc(F('Archivé')):'')+
                ' <button type="button" class="secondary" data-structured-view="'+model.id+'">'+esc(F('preview'))+'</button> '+
                (!model.archived?'<button type="button" class="secondary" data-structured-model="'+model.id+'">'+esc(F('Modifier'))+'</button> '+
                    '<button type="button" class="secondary" data-requires-server data-structured-transfer="'+model.id+'">'+esc(F('transfer_checklists'))+'</button> '+
                    '<button type="button" class="secondary" data-requires-server data-structured-event="'+model.id+'">'+esc(F('event_checklists'))+'</button> ':'')+
                archiveButton('models',model)+'<div data-structured-detail="'+model.id+'"></div></div>').join('')+
            '<details data-structured-archived="models"><summary>'+esc(F('Archivé')+' · '+F('structured_packing_models'))+'</summary><div data-archive-page></div></details>';
        element.querySelectorAll('[data-structured-archived]').forEach(details=>attachStructuredArchive(details,details.dataset.structuredArchived,live,materialLabel,archiveButton));
        const editMaterial=item=>{
            if(!live())return;
            editEpoch++;
            showForm(F('material_catalogue'),extText('name',item?.name||'','text','required maxlength="100"')+
                extText('material_category',item?.category||'','text','maxlength="80"')+
                extSelect('material_usage',['individual','reusable','shareable'].map(x=>[x,F('material_usage_'+x)]),item?.usage||'individual')+
                '<p class="full muted">'+esc(F('material_usage_help'))+'</p>',
                f=>live()?fam(path+'/materials'+(item?'/'+item.id:''),item?'PUT':'POST',{
                    name:s(f,'name'),category:s(f,'material_category'),usage:s(f,'material_usage'),...(item?{revision:item.revision}:{})}):false);
        };
        element.querySelector('#structured-material-new').onclick=()=>editMaterial(null);
        element.querySelectorAll('[data-structured-edit]').forEach(button=>button.onclick=()=>{
            const item=materials.find(x=>x.id===Number(button.dataset.structuredEdit));if(item&&!item.archived)editMaterial(item);
        });
        element.querySelectorAll('[data-structured-archive]').forEach(button=>button.onclick=async()=>{
            const [kind,raw]=button.dataset.structuredArchive.split(':');
            const item=(kind==='materials'?materials:models).find(x=>x.id===Number(raw));
            if(!live()||!item||!await confirmAction(button,item.name+'\n'+F(item.archived?'material_restore':'Archiver cet élément ? L’historique est conservé.'),F(item.archived?'material_restore':'Archiver'),!item.archived))return;
            button.disabled=true;button.dataset.adminSaving='1';
            try{await fam(path+'/'+kind+'/'+item.id+'/archive','PATCH',{revision:item.revision,archived:!item.archived});if(live())await render();}
            catch(error){if(live())toast(error.message);}
            finally{delete button.dataset.adminSaving;button.disabled=false;AdminConnection.apply();}
        });
        const editModel=async id=>{
            const epoch=++editEpoch;
            // Refresh the catalogue and model together, rejecting any later edits on save.
            const [current,model]=await Promise.all([fam(path+'/materials?active_only=true'),id?fam(path+'/models/'+id):Promise.resolve(null)]);
            if(!live()||epoch!==editEpoch||modal.open||model?.archived)return;
            const byId=new Map(current.map(item=>[item.id,item])),selected=new Map();
            const active=current.filter(item=>!item.archived);
            if(!active.length&&!model){toast(F('material_catalogue'));return;}
            showForm(F('structured_packing_models'),extText('name',model?.name||'','text','required maxlength="80"')+
                '<p class="full muted">'+esc(F('structured_packing_refresh'))+'</p>'+
                field('structured-material',F('item'),select('structured-material',[['',F('none')],...active.map(item=>[item.id,materialLabel(item)])],''),true)+
                '<button type="button" class="secondary" id="structured-add">'+esc(F('new_item'))+'</button><div id="structured-selected" class="full"></div>',
                f=>fam(path+'/models'+(model?'/'+model.id:''),model?'PUT':'POST',{
                    name:s(f,'name'),lines:structuredPackingLines(selected,f),...(model?{revision:model.revision}:{})}));
            const form=$('#editor'),slot=form.querySelector('#structured-selected'),picker=form.querySelector('#f-structured-material');
            function append(id,qty,old){
                if(selected.has(id)||selected.size>=80)return;
                const current=byId.get(id);
                const item=current&&!current.archived?current:null;
                if(!item&&!old)return;
                selected.set(id,item);
                const label=item?materialLabel(item):materialLabel({...old,id});
                const earlier=old&&item&&(old.name!==item.name||old.category!==item.category)?
                    '<p class="muted">'+esc(old.name+(old.category?' · '+old.category:'')+' → '+label)+'</p>':'';
                slot.insertAdjacentHTML('beforeend','<div class="note" data-structured-line="'+id+'"><b>'+esc(label)+'</b>'+
                    (!item?'<p class="error">'+esc(F('material_unavailable'))+'</p>':'')+earlier+
                    '<label for="structured-qty-'+id+'">'+esc(F('material_quantity'))+'</label>'+
                    '<input id="structured-qty-'+id+'" name="structured-qty-'+id+'" type="number" min="1" max="999" step="1" required value="'+qty+'">'+
                    '<button type="button" class="secondary" data-structured-remove="'+id+'">'+esc(F('Supprimer'))+'</button></div>');
                slot.querySelector('[data-structured-remove="'+id+'"]').onclick=()=>{
                    selected.delete(id);slot.querySelector('[data-structured-line="'+id+'"]').remove();
                };
            }
            for(const line of model?.lines||[])append(line.material_id,line.quantity,line);
            form.querySelector('#structured-add').onclick=()=>{
                const id=Number(picker.value);
                if(!byId.has(id)||byId.get(id).archived)return;
                if(selected.has(id)||selected.size>=80){toast(F('Vérifie les champs du formulaire.'));return;}
                append(id,1,null);picker.value='';
            };
        };
        element.querySelectorAll('[data-structured-transfer]').forEach(button=>button.onclick=()=>{
            const model=models.find(x=>x.id===Number(button.dataset.structuredTransfer));
            if(model&&!model.archived)applyTransferModel(model,element).catch(error=>{if(live())toast(error.message)});
        });
        element.querySelectorAll('[data-structured-event]').forEach(button=>button.onclick=()=>{
            const model=models.find(x=>x.id===Number(button.dataset.structuredEvent));
            if(model&&!model.archived)applyTransferModel(model,element,true).catch(error=>{if(live())toast(error.message)});
        });
        const open=id=>editModel(id).catch(error=>{if(live())toast(error.message)});
        element.querySelector('#structured-model-new').onclick=()=>open(null);
        element.querySelectorAll('[data-structured-model]').forEach(button=>button.onclick=()=>open(Number(button.dataset.structuredModel)));
        element.querySelectorAll('[data-structured-view]').forEach(button=>button.onclick=async()=>{
            const id=Number(button.dataset.structuredView),slot=element.querySelector('[data-structured-detail="'+id+'"]');
            if(slot.textContent){slot.textContent='';return;}
            button.disabled=true;
            try{
                const model=await fam(path+'/models/'+id);
                if(live())slot.innerHTML='<ul>'+model.lines.map(line=>'<li>'+esc(line.quantity+' × '+line.name+(line.category?' · '+line.category:'')+' · #'+line.material_id)+'</li>').join('')+'</ul>';
            }catch(error){if(live())toast(error.message);}
            finally{button.disabled=false;}
        });
    }catch(error){if(live()){if(error.status===404)element.hidden=true;else element.textContent=error.message;}}
}

async function renderPackingTemplateLibrary(element){
    if(!element||me?.role!=='parent'||me.scoped)return;
    const owner=me.id;
    element.innerHTML='<h3>'+esc(F('packing_templates'))+'</h3>';
    try{
        const templates=await fam('/packing-templates');
        if(!element.isConnected||me?.id!==owner||me.role!=='parent'||me.scoped)return;
        element.innerHTML='<h3>'+esc(F('packing_templates'))+'</h3>'+
            extButton('new-packing-template','new_template')+
            templates.map(t=>'<div class="note"><b>'+esc(t.name)+'</b><p>'+esc(t.items.join(', '))+'</p>'+
                '<button type="button" class="secondary" data-edit-packing-template="'+t.id+'">'+esc(F('Modifier'))+'</button> '+
                '<button type="button" class="secondary" data-apply-packing-template="'+t.id+'">'+esc(F('apply_template'))+'</button> '+
                '<button type="button" class="danger" data-delete-packing-template="'+t.id+'">'+esc(F('Supprimer'))+'</button></div>').join('');
        const edit=t=>showForm(F('packing_templates'),
            extText('name',t?.name||'','text','required maxlength="80"')+
            extLines('material',t?.items.join('\n')||''),
            f=>fam('/packing-templates'+(t?'/'+t.id:''),t?'PUT':'POST',{
                name:s(f,'name'),items:lines(s(f,'material')),...(t?{revision:t.revision}:{})
            }));
        element.querySelector('#new-packing-template').onclick=()=>edit(null);
        element.querySelectorAll('[data-edit-packing-template]').forEach(button=>button.onclick=()=>{
            const t=templates.find(x=>x.id===Number(button.dataset.editPackingTemplate));if(t)edit(t);
        });
        element.querySelectorAll('[data-apply-packing-template]').forEach(button=>button.onclick=async()=>{
            const template=templates.find(x=>x.id===Number(button.dataset.applyPackingTemplate));if(!template)return;
            button.disabled=true;
            try{await applyPackingBatch(template,element);}catch(error){toast(error.message);}
            finally{button.disabled=false;}
        });
        element.querySelectorAll('[data-delete-packing-template]').forEach(button=>button.onclick=async()=>{
            const t=templates.find(x=>x.id===Number(button.dataset.deletePackingTemplate));
            if(!t||!await confirmAction(button,F('confirm_remove'),F('Supprimer'),true))return;
            button.disabled=true;
            try{await fam('/packing-templates/'+t.id+'?revision='+t.revision,'DELETE');await render();toast(F('saved'));}
            catch(error){button.disabled=false;toast(error.message);}
        });
    }catch(error){
        if(element.isConnected&&me?.id===owner){if(error.status===404)element.hidden=true;else element.insertAdjacentHTML('beforeend','<p>'+esc(error.message)+'</p>');}
    }
}

async function sharedHomeView(){
    const homes=await fam('/shared?first='+today+'&last='+dayPlus(today,30));
    main.innerHTML=hero('KidOnTrack',F('shared_view'),F('scoped_access'))+
        homes.map((home,i)=>`<section class="card"><h2>${esc(home.child)} · ${esc(home.home)}</h2>
            <p class="muted">${F(home.can_edit?'home_edit_access':'read_only')}</p>
            ${home.events.map(event=>`<p>${esc(planClock(event.start))} · ${esc(event.title)}</p>`).join('')}
            ${home.can_edit?`<button class="secondary" data-home-events="${i}">${F('manage_home_events')}</button>`:''}</section>`).join('');
    main.querySelectorAll('[data-home-events]').forEach(button=>button.onclick=async()=>{
        const home=homes[Number(button.dataset.homeEvents)];
        const path='/shared-events';
        const scopeQuery='?'+new URLSearchParams({child_id:home.child_id,home_id:home.home_id});
        try{
            const series=await fam(path+scopeQuery);
            const section=button.closest('section');
            section.insertAdjacentHTML('beforeend',`<div class="scoped-series">
              <button data-add-home-event>${F('new_event')}</button>
              ${series.map(event=>`<div class="task row"><span class="grow">${esc(event.title)}</span>
                <button class="secondary" data-edit-home-event="${event.id}">${F('Modifier')}</button>
                <button class="danger" data-archive-home-event="${event.id}">${F('Archiver')}</button></div>`).join('')}</div>`);
            button.remove();
            const edit=event=>eventForm(event,{
                childId:home.child_id,homeId:home.home_id,
                save:body=>fam(path+(event.id?'/'+event.id:''),event.id?'PUT':'POST',body)
            });
            section.querySelector('[data-add-home-event]').onclick=()=>edit({});
            section.querySelectorAll('[data-edit-home-event]').forEach(action=>action.onclick=()=>{
                edit(series.find(event=>event.id===Number(action.dataset.editHomeEvent)));
            });
            section.querySelectorAll('[data-archive-home-event]').forEach(action=>action.onclick=async()=>{
                if(!await confirmAction(action,F('confirm_remove'),F('Archiver'),true))return;
                try{
                    await fam(path+'/'+action.dataset.archiveHomeEvent+scopeQuery,'DELETE');
                    render();
                }catch(error){toast(error.message)}
            });
        }catch(error){toast(error.message)}
    });
}

function familyCalendarRows(families,selected=''){
    const rows=[];
    const selectedIds=Array.isArray(selected)?new Set(selected.map(String)):selected?new Set([String(selected)]):null;
    for(const child of families){
        if(selectedIds&&!selectedIds.has(String(child.child_id)))continue;
        const conflicts=new Set((child.conflicts||[]).flat());
        for(const e of child.events||[]){
            const start=Date.parse(e.start),end=Date.parse(e.end);
            if(!Number.isFinite(start)||!Number.isFinite(end)||start>=end)continue;
            rows.push({event:e,childId:child.child_id,childName:child.name,start,end,
                conflict:conflicts.has(String(e.id)+':'+e.day),simultaneous:false});
        }
    }
    rows.sort((a,b)=>a.start-b.start||a.end-b.end||a.childId-b.childId||a.event.id-b.event.id);
    // Keep only the best two distinct children. This marks every actual
    // sibling overlap in two linear scans after sorting, without pair expansion.
    const busy=rows.filter(row=>!['holiday','public_holiday'].includes(row.event.kind));
    const sweep=(list,metric,overlaps)=>{
        let top=[];
        for(const row of list){
            if(top.some(x=>x.childId!==row.childId&&overlaps(row,x.value)))row.simultaneous=true;
            const value=metric(row);
            const old=top.find(x=>x.childId===row.childId);
            if(!old||value>old.value){
                top=top.filter(x=>x.childId!==row.childId);
                top.push({childId:row.childId,value});
                top.sort((a,b)=>b.value-a.value);top=top.slice(0,2);
            }
        }
    };
    sweep(busy,row=>row.end,(row,end)=>end>row.start);
    sweep([...busy].reverse(),row=>-row.start,(row,negativeStart)=>-negativeStart<row.end);
    return rows;
}
// Home IDs belong to a child; identical display names do not prove a shared household.
function familyCalendarHome(row){
    const home=row.event.start_home;
    if(home?.status==='assigned'&&Number.isSafeInteger(home.home_id)&&home.home_id>0&&typeof home.name==='string')
        return {key:'home:'+row.childId+':'+home.home_id,name:home.name,childName:row.childName,status:'assigned'};
    if(home?.status==='conflict'||home?.status==='unassigned')
        return {key:home.status,status:home.status};
    // An older server may omit the projection. Do not invent a custody status.
    return null;
}
function familyCalendarHomes(rows){
    const homes=new Map();
    for(const row of rows){
        const home=familyCalendarHome(row);
        if(home&&!homes.has(home.key))homes.set(home.key,home);
    }
    return [...homes.values()];
}
function familyCalendarFilter(rows,kinds,home=''){
    return rows.filter(row=>kinds.has(row.event.kind)&&(!home||familyCalendarHome(row)?.key===home));
}
function familyCalendarRange(value,length){
    const parse=value=>new Date(value+'T00:00:00Z');
    const chosen=parse(value);
    if(!/^\d{4}-\d{2}-\d{2}$/.test(value)||!Number.isFinite(chosen.getTime())||chosen.toISOString().slice(0,10)!==value||![1,7,31].includes(length))
        throw Error('Invalid calendar range');
    const first=length===31?value.slice(0,7)+'-01':value;
    const end=length===31?new Date(Date.UTC(chosen.getUTCFullYear(),chosen.getUTCMonth()+1,0)):new Date(chosen.getTime()+(length-1)*86400000);
    return {first,last:end.toISOString().slice(0,10)};
}
function familyCalendarDays(rows,first,last,timeZone){
    const start=Date.parse(first+'T00:00:00Z'),end=Date.parse(last+'T00:00:00Z');
    if(!Number.isFinite(start)||!Number.isFinite(end)||end<start||end-start>30*86400000)throw Error('Invalid calendar range');
    const formatter=new Intl.DateTimeFormat('en-CA',{timeZone,calendar:'gregory',numberingSystem:'latn',year:'numeric',month:'2-digit',day:'2-digit'});
    const civil=instant=>{
        const parts=Object.fromEntries(formatter.formatToParts(new Date(instant)).map(p=>[p.type,p.value]));
        return parts.year+'-'+parts.month+'-'+parts.day;
    };
    const days=[];
    for(let i=start;i<=end;i+=86400000)days.push({day:new Date(i).toISOString().slice(0,10),rows:[]});
    for(const row of rows){
        // End is exclusive. A midnight finish does not belong to the next day.
        const from=civil(row.start),through=civil(row.end-1);
        // Clamp the civil-day indices before iterating; one-day events no
        // longer scan every cell of a 31-day month.
        const lower=Math.max(0,Math.round((Date.parse(from+'T00:00:00Z')-start)/86400000));
        const upper=Math.min(days.length-1,Math.round((Date.parse(through+'T00:00:00Z')-start)/86400000));
        for(let i=lower;i<=upper;i++)days[i].rows.push(row);
    }
    return days;
}
// Flag simultaneous reservations, not proven impossibility: a parent may
// share a ride, and the planner has no route/location equivalence evidence.
function familyTransportOverlaps(rows){
    const groups=new Map();
    const add=(id,start,end,row,kind,code)=>{
        if(!Number.isSafeInteger(id)||id<1||!Number.isFinite(start)||!Number.isFinite(end)||start>=end)return;
        if(!groups.has(id))groups.set(id,[]);
        groups.get(id).push({start,end,row,kind,code});
    };
    for(const row of rows){
        row.transportOverlap=false;row.sharedTransport=false;
        const e=row.event;
        if(['holiday','public_holiday'].includes(e.kind))continue;
        add(e.driver_id,Date.parse(e.departure),row.start,row,'out',e.driver_trip);
        if(Number.isSafeInteger(e.pickup_minutes)&&e.pickup_minutes>0&&e.pickup_minutes<=1440)
            add(e.pickup_id,row.end,row.end+e.pickup_minutes*60000,row,'back',e.pickup_trip);
    }
    for(const spans of groups.values()){
        // An explicit code asserts a common route. Merge only the exact same
        // direction and interval for distinct children. Never infer sharing
        // from free-text names, proximity, or partial overlap.
        const shared=new Map(),units=[];
        for(const span of spans){
            if(typeof span.code!=='string'||!/^[A-Za-z0-9_-]{1,40}$/.test(span.code)||!Number.isSafeInteger(span.row.childId)){
                units.push({...span,rows:[span.row]});continue;
            }
            const key=JSON.stringify([span.kind,span.code,span.start,span.end]);
            if(!shared.has(key))shared.set(key,[]);
            shared.get(key).push(span);
        }
        for(const candidates of shared.values()){
            if(candidates.length>1&&new Set(candidates.map(x=>x.row.childId)).size===candidates.length){
                const members=candidates.map(x=>x.row);
                members.forEach(row=>row.sharedTransport=true);
                units.push({...candidates[0],rows:members});
            }else for(const span of candidates)units.push({...span,rows:[span.row]});
        }
        units.sort((a,b)=>a.start-b.start||a.end-b.end);
        // Outbound and return for one valid event cannot overlap. Therefore
        // every distinct overlapping unit is a separate reservation.
        let latest=-Infinity;
        for(const unit of units){
            if(latest>unit.start)unit.rows.forEach(row=>row.transportOverlap=true);
            latest=Math.max(latest,unit.end);
        }
        let earliest=Infinity;
        for(let i=units.length-1;i>=0;i--){
            const unit=units[i];
            if(earliest<unit.end)unit.rows.forEach(row=>row.transportOverlap=true);
            earliest=Math.min(earliest,unit.start);
        }
    }
    return rows;
}
function familyCalendarTransport(event){
    const out=[];
    const start=Date.parse(event.start),departure=Date.parse(event.departure),prep=Date.parse(event.preparation);
    if(Number.isFinite(departure)&&departure<=start){
        if(Number.isFinite(prep)&&prep<=departure&&prep<start)out.push({label:'prep_label',at:event.preparation});
        if(departure<start)out.push({label:'departure',at:event.departure});
    }
    if(typeof event.driver==='string'&&event.driver.trim())out.push({label:'driver',value:event.driver});
    if(typeof event.pickup==='string'&&event.pickup.trim())out.push({label:'pickup',value:event.pickup});
    if(Number.isSafeInteger(event.pickup_minutes)&&event.pickup_minutes>0&&event.pickup_minutes<=1440)
        out.push({label:'pickup_minutes',minutes:event.pickup_minutes});
    return out;
}
function familyCalendarMonthOffset(first,locale){
    let weekStart=1;
    try{
        const loc=new Intl.Locale(locale);
        const info=typeof loc.getWeekInfo==='function'?loc.getWeekInfo():loc.weekInfo;
        if(Number.isInteger(info?.firstDay)&&info.firstDay>=1&&info.firstDay<=7)weekStart=info.firstDay;
    }catch{}
    const weekday=new Date(first+'T00:00:00Z').getUTCDay()||7;
    return (weekday-weekStart+7)%7;
}

function packingProgress(items){
    return {done:items.filter(item=>item.checked===true).length,total:items.length};
}

function packingProgressMarkup(items){
    const {done,total}=packingProgress(items);
    return '<p class="row">'+(total?'<label for="packing-progress">'+esc(F('Progression'))+' '+done+' / '+total+'</label>'+
        '<progress id="packing-progress" value="'+done+'" max="'+total+'"></progress>':
        '<span>'+esc(F('Progression'))+' 0 / 0</span>')+'</p>';
}
async function renderFamilyCalendar(element){
    const owner=me,epoch=extViewEpoch,kids=users.filter(x=>x.active&&x.role==='child');
    const live=()=>element.isConnected&&me===owner&&owner?.role==='parent'&&!owner.scoped&&extViewEpoch===epoch&&extSection==='family_calendar';
    if(!live())return;
    element.innerHTML='<h2>'+esc(F('family_calendar'))+'</h2>'+
        '<fieldset class="checks"><legend>'+esc(F('Filtrer par enfant'))+'</legend>'+
        '<label><input type="checkbox" id="family-calendar-all" checked> '+esc(F('Tous les enfants'))+'</label>'+
        kids.map(x=>'<label><input type="checkbox" data-family-child="'+x.id+'" checked> '+esc(x.name)+'</label>').join('')+'</fieldset>'+
        // Persistent page fields must not reuse IDs from the modal editor.
        '<div class="fields">'+field('family-calendar-start',F('start'),input('family-calendar-start',today,'date','required'),true)+
        field('family-calendar-overview',F('calendar_overview'),select('family-calendar-overview',[[1,F('calendar_day')],[7,F('calendar_week')],[31,F('calendar_month')]],7))+'</div>'+
        extButton('family-calendar-load','preview')+'<p class="error" role="alert" id="family-calendar-error"></p>'+
        '<div id="family-calendar-overlay" aria-live="polite"></div>';
    const boxes=Array.from(element.querySelectorAll('[data-family-child]')),all=element.querySelector('#family-calendar-all');
    const target=element.querySelector('#family-calendar-overlay'),error=element.querySelector('#family-calendar-error');
    const first=element.querySelector('#f-family-calendar-start'),length=element.querySelector('#f-family-calendar-overview');
    const load=element.querySelector('#family-calendar-load');
    all.onchange=()=>{all.indeterminate=false;boxes.forEach(b=>b.checked=all.checked)};
    boxes.forEach(b=>b.onchange=()=>{all.checked=boxes.every(x=>x.checked);all.indeterminate=!all.checked&&boxes.some(x=>x.checked)});
    let loading=false;
    const draw=async()=>{
        if(!live()||loading)return;
        const selected=boxes.filter(b=>b.checked).map(b=>Number(b.dataset.familyChild));
        if(!selected.length){target.innerHTML='';error.textContent=F('Sélectionne un enfant.');return;}
        if(selected.length>20){target.innerHTML='';error.textContent=F('family_overlay_limit');return;}
        if(!first.value||!first.checkValidity())return;
        loading=true;error.textContent='';target.innerHTML='';load.disabled=true;
        const controls=[all,...boxes,first,length];controls.forEach(x=>x.disabled=true);
        try{
            const view=Number(length.value),range=familyCalendarRange(first.value,view);
            const query=new URLSearchParams({...range,child_ids:selected.join(',')});
            const families=await fam('/agenda-overlay?'+query);
            if(!live())return;
            if(families.some(family=>family.conflicts_limited))error.textContent=F('family_overlay_limit');
            const rows=familyTransportOverlaps(familyCalendarRows(families,selected));
            const timeZone=families[0]?.family_timezone;
            const dayFormat=new Intl.DateTimeFormat(language,{timeZone:'UTC',weekday:'long',year:'numeric',month:'long',day:'numeric'});
            const cellFormat=new Intl.DateTimeFormat(language,{timeZone:'UTC',weekday:'short',day:'numeric',month:'short'});
            const clock=new Intl.DateTimeFormat(language,{timeZone,hour:'2-digit',minute:'2-digit',day:'numeric',month:'short'});
            const number=new Intl.NumberFormat(language);
            const kinds=[...new Set(rows.map(row=>row.event.kind))];
            const active=new Set(kinds),homes=familyCalendarHomes(rows);
            const homeLabel=home=>home.status==='assigned'?home.childName+' · '+home.name:F(home.status);
            let chosen=first.value,activeHome='';
            target.innerHTML=(families.some(family=>family.manual_text_limited)?'<p class="error">'+esc(F('task_text_offline_limit'))+'</p>':'')+(kinds.length?'<details class="family-calendar-filters"><summary>'+esc(F('kind'))+'</summary><fieldset class="checks"><legend>'+esc(F('kind'))+'</legend>'+
                kinds.map((kind,i)=>'<label><input type="checkbox" data-family-kind="'+i+'" checked> '+esc(F(kind))+'</label>').join('')+'</fieldset></details>':'')+
                (homes.length?'<label for="family-calendar-home">'+esc(F('home_id')+' · '+F('start_time'))+
                    '<select id="family-calendar-home"><option value="">'+esc(F('all_homes'))+'</option>'+
                    homes.map(home=>'<option value="'+esc(home.key)+'">'+esc(homeLabel(home))+'</option>').join('')+'</select></label>':'')+
                '<div class="family-calendar-grid" data-columns="'+(view===1?1:7)+'" id="family-calendar-days"></div>'+
                '<section id="family-calendar-day-detail"></section>'+
                '<section id="family-stay-selection" hidden><p id="family-stay-selected" aria-live="polite"></p>'+
                '<ul id="family-stay-summary"></ul><div class="actions"><button type="button" class="secondary" id="family-stay-edit" disabled>'+esc(F('edit_event'))+'</button>'+
                '<button type="button" class="danger" id="family-stay-archive" disabled>'+esc(F('batch_archive_title'))+'</button></div></section>';
            const grid=target.querySelector('#family-calendar-days'),detail=target.querySelector('#family-calendar-day-detail');
            const dateOf=day=>new Date(day+'T00:00:00Z');
            let days=[];
            const selectedStays=new Map(),stayPanel=target.querySelector('#family-stay-selection');
            const archiveButton=target.querySelector('#family-stay-archive'),editButton=target.querySelector('#family-stay-edit');
            let selectionVersion=0,reviewing=false;
            const stayLabel=row=>row.childName+' · '+freeTextLabel(row.event);
            const updateStays=()=>{
                stayPanel.hidden=!selectedStays.size;
                target.querySelector('#family-stay-selected').textContent=F('series')+' ('+selectedStays.size+' / 20)';
                target.querySelector('#family-stay-summary').innerHTML=[...selectedStays.values()].map(row=>'<li>'+esc(stayLabel(row))+'</li>').join('');
                archiveButton.disabled=editButton.disabled=reviewing||selectedStays.size<2||selectedStays.size>20;
            };
            const clearStays=()=>{selectedStays.clear();selectionVersion++;updateStays()};
            archiveButton.onclick=async()=>{
                if(!live()||reviewing||selectedStays.size<2||selectedStays.size>20)return;
                const selectedVersion=selectionVersion,event_ids=[...selectedStays.keys()];
                reviewing=true;updateStays();error.textContent='';
                try{
                    const body={event_ids};
                    const result=await planApi('/series/batch-archive','POST',body);
                    if(!live()||selectionVersion!==selectedVersion||!target.contains(archiveButton)||modal.open)return;
                    showForm(F('batch_archive_title'),'<p class="full">'+esc(F('batch_archive_help'))+'</p>'+
                        result.reports.map(report=>{
                            const e=report.event,r=e.repeat;
                            return '<article class="note full"><b>'+esc(report.child_name+' · '+e.title)+'</b><p>'+esc(F(e.kind))+' · '+esc(e.timezone)+'</p><p>'+esc(r.start+' · '+F(r.frequency)+' × '+r.interval+(r.until?' → '+r.until:''))+'</p><p>'+esc(e.start_time+' → +'+localizedCount('duration_days',e.end_day_offset)+' '+e.end_time)+'</p></article>';
                        }).join(''),()=>planApi('/series/batch-archive','POST',{...body,confirm:true,revision:result.revision}));
                    $('#editor button[type="submit"]').textContent=F('Archiver');
                }catch(e){if(live()&&target.contains(archiveButton))error.textContent=e.message;}
                finally{reviewing=false;if(live()&&target.contains(archiveButton))updateStays();}
            };
            editButton.onclick=async()=>{
                if(!live()||reviewing||selectedStays.size<2||selectedStays.size>20)return;
                const selectedVersion=selectionVersion,event_ids=[...selectedStays.keys()];
                reviewing=true;updateStays();error.textContent='';
                try{
                    const body={event_ids};
                    const result=await planApi('/series/batch-edit','POST',body);
                    if(!live()||selectionVersion!==selectedVersion||!target.contains(editButton)||modal.open)return;
                    const key=(id,name)=>'stay-'+id+'-'+name;
                    showForm(F('edit_event')+' · '+F('series'),result.reports.map(report=>{
                        const e=report.event,r=e.repeat,id=report.id;
                        const item=(name,value,type,extra='')=>field(key(id,name),F(name),input(key(id,name),value,type,extra));
                        return '<fieldset class="full"><legend>'+esc(report.child_name+' · '+e.title)+'</legend><p>'+esc(F('frequency')+': '+F(r.frequency))+'</p><div class="fields">'+
                            item('title',e.title,'text','required maxlength="120"')+
                            item('start',r.start,'date',r.frequency==='once'?'required':'required readonly')+
                            item('start_time',e.start_time.slice(0,5),'time','required')+
                            item('end_time',e.end_time.slice(0,5),'time','required')+
                            item('end_day_offset',e.end_day_offset,'number','required min="0" max="366"')+
                            item('timezone',e.timezone,'text','required maxlength="64"')+'</div></fieldset>';
                    }).join(''),form=>{
                        const changes=result.reports.map(report=>{
                            const e=report.event,id=report.id,get=name=>s(form,key(id,name));
                            const clock=name=>get(name)===e[name].slice(0,5)?e[name]:get(name);
                            return {event_id:id,title:get('title'),start:get('start'),start_time:clock('start_time'),end_time:clock('end_time'),
                                end_day_offset:Number(get('end_day_offset')),timezone:get('timezone')};
                        });
                        return planApi('/series/batch-edit','POST',{...body,confirm:true,revision:result.revision,changes});
                    });
                }catch(e){if(live()&&target.contains(editButton))error.textContent=e.message;}
                finally{reviewing=false;if(live()&&target.contains(editButton))updateStays();}
            };
            const showDay=()=>{
                if(!live())return;
                const current=days.find(day=>day.day===chosen)||days[0];
                if(!current)return;
                chosen=current.day;
                grid.querySelectorAll('[data-family-day]').forEach(button=>button.setAttribute('aria-pressed',String(button.dataset.familyDay===chosen)));
                detail.innerHTML='<h3>'+esc(dayFormat.format(dateOf(chosen)))+'</h3>'+
                    (current.rows.length?current.rows.map(row=>{
                        const e=row.event,home=familyCalendarHome(row);
                        return '<article class="note"><b>'+esc(row.childName)+' · '+esc(freeTextLabel(e))+'</b>'+
                            '<p>'+esc(clock.format(new Date(e.start)))+' – '+esc(clock.format(new Date(e.end)))+' · '+esc(F(e.kind))+'</p>'+
                            (home?'<p>'+esc(F('home_id')+' · '+F('start_time')+': '+(home.status==='assigned'?home.name:F(home.status)))+'</p>':'')+
                            familyCalendarTransport(e).map(info=>'<p>'+esc(F(info.label)+': '+(info.at?clock.format(new Date(info.at)):info.minutes?number.format(info.minutes)+' min':info.value))+'</p>').join('')+
                            (row.conflict?'<p class="muted"><strong>'+esc(F('conflicts'))+'</strong></p>':'')+
                            (row.simultaneous?'<p class="muted">'+esc(F('family_simultaneous'))+'</p>':'')+
                            (row.sharedTransport?'<p class="muted">'+esc(F('transport_shared'))+'</p>':'')+
                            (row.transportOverlap?'<p class="error">'+esc(F('transport_overlap'))+'</p>':'')+
                            (['trip','camp','stage'].includes(e.kind)?'<label><input type="checkbox" data-stay-series="'+Number(e.id)+'" '+(selectedStays.has(e.id)?'checked':'')+'> '+esc(F('series'))+'</label>':'')+'</article>';
                    }).join(''):'<p>'+esc(F('no_events'))+'</p>');
                detail.querySelectorAll('[data-stay-series]').forEach(input=>input.onchange=()=>{
                    const id=Number(input.dataset.staySeries),row=current.rows.find(row=>row.event.id===id);
                    if(!row)return;
                    if(input.checked){
                        if(selectedStays.size>=20&&!selectedStays.has(id)){input.checked=false;error.textContent=F('family_overlay_limit');return;}
                        selectedStays.set(id,row);
                    }else selectedStays.delete(id);
                    selectionVersion++;
                    detail.querySelectorAll('[data-stay-series]').forEach(box=>{box.checked=selectedStays.has(Number(box.dataset.staySeries))});
                    updateStays();
                });
                updateStays();
            };
            const showGrid=()=>{
                if(!live())return;
                // Only the chosen day receives full event cards. Keep the grid
                // bounded even for 2,000 events spanning all 31 civil days.
                days=familyCalendarDays(familyCalendarFilter(rows,active,activeHome),range.first,range.last,timeZone);
                if(!days.some(day=>day.day===chosen))chosen=range.first;
                const offset=view===31?familyCalendarMonthOffset(range.first,language):0;
                grid.innerHTML='<span class="family-calendar-blank" aria-hidden="true"></span>'.repeat(offset)+days.map(day=>{
                    const label=dayFormat.format(dateOf(day.day));
                    return '<button type="button" class="family-calendar-cell" data-family-day="'+day.day+'" aria-pressed="'+(day.day===chosen)+'" aria-label="'+esc(label+' · '+localizedCount('event_count',day.rows.length))+'">'+
                        '<span class="family-calendar-date">'+esc(cellFormat.format(dateOf(day.day)))+'</span>'+
                        '<span class="family-calendar-count">'+esc(number.format(day.rows.length))+'</span>'+
                        day.rows.slice(0,2).map(row=>'<span class="family-calendar-chip">'+esc(row.childName+' · '+freeTextLabel(row.event))+'</span>').join('')+
                        (day.rows.length>2?'<span class="family-calendar-chip">+'+esc(number.format(day.rows.length-2))+'</span>':'')+'</button>';
                }).join('');
                grid.querySelectorAll('[data-family-day]').forEach(button=>button.onclick=()=>{chosen=button.dataset.familyDay;showDay()});
                showDay();
            };
            target.querySelectorAll('[data-family-kind]').forEach(input=>input.onchange=()=>{
                const kind=kinds[Number(input.dataset.familyKind)];
                if(input.checked)active.add(kind);else active.delete(kind);
                clearStays();showGrid();
            });
            const homeSelect=target.querySelector('#family-calendar-home');
            if(homeSelect)homeSelect.onchange=()=>{activeHome=homeSelect.value;clearStays();showGrid()};
            showGrid();
        }catch(e){if(live())error.textContent=e.message;}
        finally{loading=false;if(live()){controls.forEach(x=>x.disabled=false);load.disabled=false;}}
    };
    load.onclick=draw;
    await draw();
}

function custodyReviewMarkup(result,review){
    if(review){
        const {zone,label,child}=review;
        const fmt=new Intl.DateTimeFormat(language,{timeZone:zone,weekday:'short',day:'numeric',month:'short',year:'numeric',hour:'2-digit',minute:'2-digit'});
        return result.reports.map(report=>{
            const rows=report.segments, clashes=rows.filter(x=>x.status==='conflict');
            const segment=x=>'<p class="'+(x.status==='conflict'?'error':'')+'">'+
                esc(fmt.format(new Date(x.start)))+' → '+esc(fmt.format(new Date(x.end)))+'<br><b>'+esc(x.name||F(x.status))+'</b></p>';
            return '<article class="full stay-summary"><strong>'+esc(child+' · '+label)+'</strong>'+
                (clashes.length?'<p role="alert" class="error">'+esc(F('conflict'))+' ('+clashes.length+')</p>'+clashes.map(segment).join(''):'')+
                rows.filter(x=>x.home_id===report.home_id).slice(0,3).map(segment).join('')+
                '<details><summary>'+esc(F('preview_year'))+'</summary>'+rows.map(segment).join('')+'</details></article>';
        }).join('');
    }
    return '<p class="full">'+esc(F('preview_year'))+'</p>'+result.reports.map(report=>{
        const kid=users.find(x=>x.id===report.child_id);
        return '<article class="note full"><h3>'+esc(kid?.name||String(report.child_id))+'</h3><p>'+
            esc(fmt(report.first)+' – '+fmt(report.last))+'</p>'+
            report.segments.map(x=>'<p>'+esc(planClock(x.start))+' – '+esc(planClock(x.end))+' · '+esc(x.name||F(x.status))+'</p>').join('')+'</article>';
    }).join('');
}
async function reviewCustody(path,body,editor,owner,zone){
    const current=apiGuard();
    const result=await fam(path,'POST',body);
    if(!modal.open||$('#editor')!==editor||me?.id!==owner)return false;
    // The preview is the confirmation screen. Embedded browsers can silently
    // dismiss window.confirm, so keep the warning beside the final Save button.
    const warning='<p id="custody-confirm" class="full note">'+esc(F('custody_confirm'))+'</p>';
    showForm(F('preview'),custodyReviewMarkup(result,zone)+warning,()=>commitReviewedForm(async()=>{
        current();
        const saved=await fam(path,'POST',{...body,confirm:true,review:result.review});
        if(!saved.confirmed||saved.review!==result.review)throw Error(F('calendar_conflict'));
    }));
    $('#editor button[type=submit]').setAttribute('aria-describedby','custody-confirm');
    const heading=$('#editor-heading');
    heading.tabIndex=-1;
    heading.focus({preventScroll:true});
    return false;
}
function readCustodyEdit(form,original){
    const span=readSpan(form,original.child_id);
    // The ordinary time inputs edit minutes. Preserve an existing seconds or
    // fractional-seconds value if its displayed minute was not changed.
    for(const key of ['start_time','end_time']){
        if(span[key]===original[key].slice(0,5))span[key]=original[key];
    }
    const home_id=Number(s(form,'home_id'));
    if(!Number.isSafeInteger(home_id)||home_id<=0)throw Error(F('Vérifie les champs du formulaire.'));
    return {...original,...span,home_id,priority:Number(s(form,'priority')),
        start_anchor:s(form,'start_anchor'),end_anchor:s(form,'end_anchor'),
        start_offset:Number(s(form,'start_offset')),end_offset:Number(s(form,'end_offset'))};
}
async function editCustodyRule(id,element){
    const owner=me?.id,childId=extChild;
    const current=await fam('/custody/'+id+'/revision');
    if(!element.isConnected||me?.id!==owner||Number(current.rule.child_id)!==Number(childId)||extChild!==childId)return;
    const rule=current.rule,homes=extHomes.slice();
    if(!homes.length){toast(F('create_home_first'));return;}
    const validHome=homes.some(h=>Number(h.id)===Number(rule.home_id));
    if(validHome&&simpleStay(rule)){
        SetupGuide.stay(users.find(k=>k.id===childId),homes,()=>element.isConnected&&extChild===childId&&me?.id===owner,{...current,id});
        return;
    }
    showForm(F('custody_tools'),
        planSelect('home_id',[['',F('none')],...homes.map(h=>[h.id,h.name])],validHome?rule.home_id:'')+
        planSelect('priority',[[0,F('usual')],[10,F('special')],[20,F('exception')]],rule.priority)+
        planRepeat(rule)+
        planSelect('start_anchor',['fixed','first_class','last_class'],rule.start_anchor)+
        planSelect('end_anchor',['fixed','first_class','last_class'],rule.end_anchor)+
        planInput('start_offset',rule.start_offset,'number','min="-720" max="720" required')+
        planInput('end_offset',rule.end_offset,'number','min="-720" max="720" required'),
        form=>reviewCustody('/custody/'+id+'/review',{revision:current.revision,rule:readCustodyEdit(form,rule)},$('#editor'),owner));
    $('#editor button[type="submit"]').textContent=F('preview');
}
async function copyCustodyRule(id,element){
    const owner=me?.id,childId=extChild;
    const current=await fam('/custody/'+id+'/revision');
    if(!element.isConnected||me?.id!==owner||current.rule.child_id!==childId)return;
    const kids=users.filter(x=>x.role==='child'&&x.active&&x.id!==childId);
    if(!kids.length){toast(F('create_child_first'));return;}
    // Fetch household lists sequentially; no large concurrent planner workload.
    const options=[];
    for(const kid of kids){
        const homes=await planApi('/homes?child_id='+kid.id);
        if(!element.isConnected||me?.id!==owner||extChild!==childId)return;
        if(homes.length)options.push({kid,homes});
    }
    if(!options.length){toast(F('create_home_first'));return;}
    showForm(F('custody_copy'),'<p class="full">'+esc(F('custody_copy_help'))+'</p>'+
        options.map(({kid,homes})=>'<section class="note full">'+check('copy-'+kid.id,kid.name,false)+
            field('copy-home-'+kid.id,F('home_id'),select('copy-home-'+kid.id,homes.map(h=>[h.id,h.name]),homes[0].id))+
            field('copy-start-'+kid.id,F('start'),input('copy-start-'+kid.id,current.rule.repeat.start>today?current.rule.repeat.start:today,'date','required min="'+esc(today)+'"'))+'</section>').join(''),
        form=>{
            const targets=options.filter(({kid})=>on(form,'copy-'+kid.id)).map(({kid})=>({child_id:kid.id,
                home_id:Number(s(form,'copy-home-'+kid.id)),start:s(form,'copy-start-'+kid.id)}));
            if(!targets.length||targets.length>20)throw Error(F('Vérifie les champs du formulaire.'));
            return reviewCustody('/custody/'+id+'/copy',{revision:current.revision,targets},$('#editor'),owner);
        });
    $('#editor button[type="submit"]').textContent=F('preview');
}

function tomorrowViewCurrent(element,owner,childId,epoch){
    return !!(element?.isConnected&&owner&&!owner.scoped&&me===owner&&extViewEpoch===epoch&&extSection==='tomorrow'&&extChild===childId);
}
function attachPackingSummary(details,childId,day,live){
    if(!details)return;
    const slot=details.querySelector('[data-packing-summary]');
    let epoch=0;
    async function refresh(){
        const generation=++epoch;
        if(!live()||!details.open)return;
        slot.textContent=F('calendar_loading');
        try{
            const data=await fam('/structured-packing-summary?'+new URLSearchParams({child_id:String(childId),day}));
            if(!live()||!details.open||generation!==epoch)return;
            slot.innerHTML=data.groups.length?data.groups.map(group=>{
                const first=group.needs[0];
                return '<article class="note"><b>'+esc(first.name+' · #'+group.material_id)+'</b><p>'+
                    esc(F('Progression')+' '+group.checked+' / '+group.required)+' · '+esc(F('material_usage_'+group.usage))+'</p>'+
                    (['reusable','shareable'].includes(group.usage)?'<p class="muted">'+esc(F('material_minimum')+' '+group.minimum_quantity)+'</p>':'')+'<ul>'+
                    group.needs.map(need=>'<li>'+esc((need.checked?'✓ ':'')+need.quantity+' × '+need.name+
                        (need.category?' · '+need.category:'')+' · '+F('material_usage_'+need.usage)+' · '+need.title+' · '+transferClock(need.at,data.family_timezone))+'</li>').join('')+
                    '</ul></article>';
            }).join(''):'<p>'+esc(F('no_events'))+'</p>';
        }catch(error){if(live()&&details.open&&generation===epoch)slot.textContent=error.message;}
    }
    details.ontoggle=()=>{if(details.open)void refresh();else{epoch++;slot.textContent='';}};
    return refresh;
}
async function renderTomorrow(element,childId,isParent,owner,epoch){
    const live=()=>tomorrowViewCurrent(element,owner,childId,epoch);
    if(!live())return;
    const d=await fam('/tomorrow?child_id='+childId);
    if(!live())return;
    today=dayPlus(d.day,-1);
    element.innerHTML='<h2>'+esc(F('tomorrow'))+' · '+esc(fmt(d.day))+'</h2><div id="tomorrow-progress">'+packingProgressMarkup(d.items)+'</div>'+
        (d.manual_text_limited?'<p class="error">'+esc(F('task_text_offline_limit'))+'</p>':'')+
        (d.items.map((x,i)=>'<label class="plan-pack"><input type="checkbox" data-tom="'+i+'" '+(x.checked?'checked':'')+'> '+esc(x.name)+' <small>'+esc(x.events.map(e=>freeTextLabel(e)).join(' · '))+'</small></label>').join('')||esc(F('no_events')))+
        '<details id="packing-summary-view"><summary>'+esc(F('packing_summary'))+'</summary><p class="muted">'+esc(F('packing_summary_help'))+'</p><div data-packing-summary></div></details>'+
        '<section id="event-checklists-view"></section><section id="transfer-checklists-view"></section>';
    const refreshSummary=attachPackingSummary(element.querySelector('#packing-summary-view'),childId,d.day,live);
    const boxes=Array.from(element.querySelectorAll('[data-tom]'));
    let mutating=false;
    boxes.forEach(b=>b.onchange=async()=>{
        const x=d.items[Number(b.dataset.tom)];
        if(!live()||!element.contains(b)||!x||mutating)return;
        const checked=b.checked;
        mutating=true;
        boxes.forEach(box=>box.disabled=true);
        try{
            for(const e of x.events){
                if(me!==owner)return;
                await planApi('/packing/'+e.event,'PUT',{day:e.day,item:x.name,checked});
            }
            x.checked=checked;
            if(live()){element.querySelector('#tomorrow-progress').innerHTML=packingProgressMarkup(d.items);toast(F('saved'));}
        }catch(e){if(live()){toast(e.message);await render();}}
        finally{mutating=false;boxes.forEach(box=>box.disabled=false);}
    });
    await renderTransferLists(element.querySelector('#event-checklists-view'),childId,isParent,true,live,refreshSummary);
    if(live())await renderTransferLists(element.querySelector('#transfer-checklists-view'),childId,isParent,false,live,refreshSummary);
}
async function extendedView(){
 const viewEpoch=++extViewEpoch,viewOwner=me;
 if(me.scoped){await sharedHomeView();return}
 const parent=me.role==='parent';if(parent){const loadedUsers=await api('/users');if(me!==viewOwner||viewEpoch!==extViewEpoch)return;users=loadedUsers;const kids=users.filter(x=>x.role==='child'&&x.active);if(!kids.length){main.innerHTML=hero('KidOnTrack',F('family_tools'),F('create_child_first'));return}if(!kids.some(x=>x.id===extChild))extChild=kids[0].id}else extChild=me.id;
 const sections=parent?['tomorrow','notes','appearance','push','family_calendar','school_sync','documents','advanced_tasks','event_settings','custody_tools','catalog_edit','templates','coparents','integrations','calendar_sync','rewards']:['tomorrow','notes','appearance','push','timer','rewards'];if(parent){try{if(sessionStorage.getItem('kot-open-calendar')==='1'){sessionStorage.removeItem('kot-open-calendar');extSection='calendar_sync'}}catch{}}if(!sections.includes(extSection))extSection='tomorrow';
 main.innerHTML=hero('KidOnTrack',F('family_tools'),me.name)+`<section class="card tool-navigation">${toolGroups(sections)}${parent?`<select id="ext-child" aria-label="${F('Enfant')}">${users.filter(x=>x.role==='child'&&x.active).map(x=>`<option value="${x.id}" ${x.id===extChild?'selected':''}>${esc(x.name)}</option>`).join('')}</select>`:''}</section><section id="ext-content" class="card"><p>…</p></section>`;
 main.querySelectorAll('[data-section]').forEach(b=>b.onclick=async()=>{
     const section=b.dataset.section;
     extSection=section;
     await render();
     if(tab!=='extended'||extSection!==section||me!==viewOwner||modal.open)return;
     const target=main.querySelector('#ext-content');
     if(target){
         target.tabIndex=-1;
         target.focus({preventScroll:true});
         target.scrollIntoView({block:'start'});
     }
 });if($('#ext-child'))$('#ext-child').onchange=e=>{extChild=Number(e.target.value);render()};const el=$('#ext-content'),q='?child_id='+extChild;
 if(extSection==='calendar_sync'){await showCalendarSync(el,extChild);return}
 if(extSection==='rewards'){await showRewards(el,extChild,parent);return}
 if(extSection==='tomorrow'){await renderTomorrow(el,extChild,parent,viewOwner,viewEpoch);return}
 if(extSection==='notes'){const n=await fam('/notes'+q);el.innerHTML=`<h2>${F('notes')}</h2>${extButton('new-note','new_note')}${n.map(x=>`<article class="note"><b>${esc(x.author_name)} · ${F(x.kind)}</b><p>${esc(freeTextLabel(x,'body'))}</p>${x.manual_text_limited?`<p class="muted">${esc(F('task_text_offline_limit'))}</p>`:''}${parent?`<button class="secondary" data-note-text="${x.id}">${esc(F('task_text_variants'))}</button>`:''}${parent&&!x.resolved?`<button data-resolve="${x.id}">${F('resolve')}</button>`:x.resolved?F('resolved'):''}</article>`).join('')}`;$('#new-note').onclick=()=>showForm(F('new_note'),extLines('body')+extSelect('kind',[['note',F('note')],['help',F('help')]],'note'),f=>fam('/notes','POST',{child_id:extChild,body:s(f,'body'),kind:s(f,'kind')}));el.querySelectorAll('[data-note-text]').forEach(x=>x.onclick=()=>editFreeText('note',Number(x.dataset.noteText),el,'notes'));el.querySelectorAll('[data-resolve]').forEach(x=>x.onclick=async()=>{await fam('/notes/'+x.dataset.resolve+'/resolve','PUT');render()});return}
 if(extSection==='appearance'){const v=await fam('/options');el.innerHTML=`<h2>${F('appearance')}</h2><form id="look">${extSelect('palette',['mint','ocean','sunset','lavender','berry','forest'].map(x=>[x,F(x)]),v.palette)}${avatarPicker(v.avatar)}${['sound','animations','large_text','encouragements'].map(k=>`<label class="plan-pack"><input type="checkbox" name="${k}" ${v[k]?'checked':''} ${k==='offline'&&(parent||!paired)?'disabled':''}>${F(k)}</label>`).join('')}<button>${F('save')}</button></form>`;$('#look').onsubmit=async e=>{e.preventDefault();const f=new FormData(e.target),b={palette:f.get('palette'),avatar:f.get('avatar'),offline_days:v.offline_days||1,offline:!!v.offline};for(const k of ['sound','animations','large_text','encouragements'])b[k]=f.has(k);await fam('/options','PUT',b);applyOptions(b);toast(F('saved'));render()};return}
 if(extSection==='push'){el.innerHTML=`<h2>${F('push')}</h2><p>${F('push_explain')}</p><label>${F('quiet_start')} <input type="time" id="quiet-start"></label><label>${F('quiet_end')} <input type="time" id="quiet-end"></label><div class="actions">${extButton('push-on','enable_push')}${extButton('push-off','disable_push')}${extButton('push-test','test_push')}</div><div id="recent-reminders"></div><div id="rules"></div>`;for(const [id,fn] of [['push-on',setupPush],['push-off',disablePush],['push-test',()=>rem('/test','POST').then(()=>toast(F('queued')))]])$('#'+id).onclick=()=>fn().catch(e=>toast(e.message));await recentReminders();if(parent){const [rules,events,tasks]=await Promise.all([rem('/rules'+q),planApi('/series'+q),api('/tasks')]);$('#rules').innerHTML=`<h3>${F('rules')}</h3>${extButton('new-rule','new_rule')}${rules.map(x=>`<p>${esc(x.event_id?events.find(e=>e.id===x.event_id)?.title:tasks.find(t=>t.id===x.task_id)?.title)} · ${F(x.anchor)} − ${x.minutes} min <button data-rule="${x.id}">${F('Supprimer')}</button></p>`).join('')}`;$('#new-rule').onclick=()=>chooseReminder(extChild,events,tasks);el.querySelectorAll('[data-rule]').forEach(x=>x.onclick=async()=>{await rem('/rules/'+x.dataset.rule,'DELETE');render()})}return}
 if(extSection==='timer'){const a=await planApi('/agenda?child_id='+extChild+'&first='+today+'&last='+dayPlus(today,1));const e=a.events.filter(x=>!['holiday','public_holiday'].includes(x.kind)&&Date.parse(x.departure)>Date.now()).sort((a,b)=>Date.parse(a.departure)-Date.parse(b.departure))[0];el.innerHTML=`<h2>${F('timer')}</h2><p id="timer-label">${e?esc(F('next_departure')+' · '+freeTextLabel(e)):''}</p><div class="big" id="countdown"></div><div class="actions timer-presets">${[5,10,15,30].map(m=>`<button type="button" class="secondary" data-minutes="${m}">${m} min</button>`).join('')}</div><label>${F('minutes')} <input type="number" id="duration" value="10" min="1" max="120"></label>${extButton('timer-go','start_timer')}`;let target=e?Date.parse(e.departure):0,handle=null;const node=$('#countdown');function update(){if(node!==$('#countdown'))return;const sec=Math.max(0,Math.ceil((target-Date.now())/1000));node.textContent=(sec>=3600?String(Math.floor(sec/3600)).padStart(2,'0')+':':'')+String(Math.floor(sec/60)%60).padStart(2,'0')+':'+String(sec%60).padStart(2,'0');if(sec>0)handle=setTimeout(update,1000);else if(target){target=0;soundDone()}}update();el.querySelectorAll('[data-minutes]').forEach(button=>button.onclick=()=>{
        $('#duration').value=button.dataset.minutes;
        el.querySelectorAll('[data-minutes]').forEach(x=>x.setAttribute('aria-pressed',String(x===button)));
    });$('#duration').oninput=()=>el.querySelectorAll('[data-minutes]').forEach(x=>x.removeAttribute('aria-pressed'));
    $('#timer-go').onclick=()=>{clearTimeout(handle);$('#timer-label').textContent='';target=Date.now()+Math.max(1,Math.min(120,Number($('#duration').value)||1))*60000;update()};return}
 if(extSection==='family_calendar'){await renderFamilyCalendar(el);return}
 if(extSection==='school_sync'){await showSchoolSync(el,q);return}
 if(extSection==='documents'){showDocuments(el);return}
 if(extSection==='advanced_tasks'){extTasks=await api('/tasks');extEvents=await planApi('/series'+q);el.innerHTML=`<h2>${F('advanced_tasks')}</h2><p>${F('drag_hint')}</p><div id="task-sort">${extTasks.filter(x=>x.active).map(x=>`<div class="task row" draggable="true" data-sort="${x.id}"><span class="grow">↕ ${esc(x.title)}</span><button data-task-options="${x.id}">${F('Modifier')}</button><button class="secondary" data-task-text="${x.id}">${F('task_text_variants')}</button><button data-up="${x.id}">↑</button><button data-down="${x.id}">↓</button></div>`).join('')}</div>${extButton('save-order','save')}`;el.querySelectorAll('[data-task-text]').forEach(x=>x.onclick=()=>editTaskText(Number(x.dataset.taskText),el));const sort=$('#task-sort');let dragging=null;sort.querySelectorAll('[data-sort]').forEach(x=>{x.ondragstart=()=>dragging=x;x.ondragover=e=>e.preventDefault();x.ondrop=e=>{e.preventDefault();if(dragging&&dragging!==x)sort.insertBefore(dragging,x)};x.querySelector('[data-up]').onclick=()=>{if(x.previousElementSibling)sort.insertBefore(x,x.previousElementSibling)};x.querySelector('[data-down]').onclick=()=>{if(x.nextElementSibling)sort.insertBefore(x.nextElementSibling,x)}});$('#save-order').onclick=()=>fam('/reorder','PUT',{ids:[...sort.children].map(x=>Number(x.dataset.sort))}).then(()=>toast(F('saved'))).catch(e=>toast(e.message));el.querySelectorAll('[data-task-options]').forEach(x=>x.onclick=async()=>{const id=Number(x.dataset.taskOptions),o=await fam('/task-options/'+id);showForm(F('advanced_tasks'),extLines('steps',o.steps.join('\n'))+extSelect('event_id',[['',F('none')],...extEvents.map(e=>[e.id,e.title])],o.event_id??'')+extSelect('stay_event_id',[['',F('none')],...extEvents.filter(x=>['camp','trip','stage'].includes(x.kind)).map(x=>[x.id,x.title])],o.stay_event_id??'')+`<fieldset class="full checks"><legend>${esc(F('stay_kinds'))}</legend>${['stage','camp','trip'].map(kind=>check('stay_kind_'+kind,F(kind),(o.stay_kinds||[]).includes(kind))).join('')}</fieldset>`+extSelect('anchor',['preparation','departure','start','end'].map(x=>[x,F(x)]),o.anchor)+extText('offset',o.offset,'number')+check('custom_repeat',F('frequency'),!!o.repeat)+repeatFields(o.repeat||{start:today,frequency:'weekly'})+field('once_per_custody',F('once_per_custody'),check('once_per_custody',F('once_per_custody'),o.once_per_custody))+ `<p class="full muted">${F('custody_task_help')}</p>`+field('during_stay',F('during_stay'),check('during_stay',F('during_stay'),o.during_stay)),f=>fam('/task-options/'+id,'PUT',{steps:lines(s(f,'steps')),event_id:s(f,'event_id')?Number(s(f,'event_id')):null,anchor:s(f,'anchor'),offset:Number(s(f,'offset')),repeat:on(f,'custom_repeat')?readRepeat(f):null,stay_event_id:s(f,'stay_event_id')?Number(s(f,'stay_event_id')):null,stay_kinds:['stage','camp','trip'].filter(kind=>on(f,'stay_kind_'+kind)),during_stay:on(f,'during_stay'),once_per_custody:on(f,'once_per_custody')}))});return}
 if(extSection==='event_settings'){extEvents=await planApi('/series'+q);el.innerHTML=`<h2>${F('event_settings')}</h2>${extButton('subject-material','subject_material')}${extEvents.map(x=>`<div class="task row"><span class="grow">${esc(x.title)}</span><button data-event-settings="${x.id}">${F('Modifier')}</button>${!['holiday','public_holiday'].includes(x.kind)?`<button class="secondary" data-event-text="${x.id}">${esc(F('task_text_variants'))}</button>`:''}${x.repeat.frequency!=='once'&&!['holiday','public_holiday'].includes(x.kind)?'<button data-series-packing="'+x.id+'" data-requires-server>'+esc(F('series_packing_rule'))+'</button>':''}</div>`).join('')}`;$('#subject-material').onclick=()=>showForm(F('subject_material'),extText('subject')+extLines('material'),f=>fam('/subject-material','PUT',{child_id:extChild,subject:s(f,'subject'),items:lines(s(f,'material'))}));el.querySelectorAll('[data-event-text]').forEach(x=>x.onclick=()=>editFreeText('event',Number(x.dataset.eventText),el,'event_settings'));el.querySelectorAll('[data-series-packing]').forEach(button=>button.onclick=()=>{const event=extEvents.find(x=>x.id===Number(button.dataset.seriesPacking));if(event)editSeriesPacking(event,el).catch(error=>{if(el.isConnected)toast(error.message)})});el.querySelectorAll('[data-event-settings]').forEach(x=>x.onclick=async()=>{const id=Number(x.dataset.eventSettings),owner=me,epoch=extViewEpoch,childId=extChild;
        const [o,transportParents,homes]=await Promise.all([fam('/event-options/'+id),fam('/transport-parents'),planApi('/homes'+q)]);
        if(!el.isConnected||me!==owner||extViewEpoch!==epoch||extChild!==childId||modal.open)return;
        showForm(F('event_settings'),extText('subject',o.subject)+field('school_during_holidays',F('school_during_holidays'),check('school_during_holidays',F('school_during_holidays'),!!o.school_during_holidays))+extText('presence',o.presence)+extSelect('routine',[['normal',F('normal')],['suspend',F('suspend')],['replace',F('replace_routine')]],o.routine)+'<details class="full" '+(o.driver||o.driver_id||o.pickup||o.pickup_id?'open':'')+'><summary>'+esc(F('driver')+' · '+F('pickup'))+'</summary>'+extText('driver',o.driver)+extSelect('driver_id',[['',F('none')],...transportParents.map(x=>[x.id,x.name+(transportParents.filter(p=>p.name===x.name).length>1?' · #'+x.id:'')])],o.driver_id??'')+extText('driver_trip',o.driver_trip||'','text','maxlength="40" pattern="[A-Za-z0-9_-]*"')+extText('pickup',o.pickup)+extSelect('pickup_id',[['',F('none')],...transportParents.map(x=>[x.id,x.name+(transportParents.filter(p=>p.name===x.name).length>1?' · #'+x.id:'')])],o.pickup_id??'')+extText('pickup_trip',o.pickup_trip||'','text','maxlength="40" pattern="[A-Za-z0-9_-]*"')+'<p class="full muted">'+esc(F('transport_shared_help'))+'</p>'+extText('pickup_minutes',o.pickup_minutes,'number')+'</details>'+homeMinutes(homes,o),f=>{if(!el.isConnected||me!==owner||extViewEpoch!==epoch||extChild!==childId)return false;return fam('/event-options/'+id,'PUT',{subject:s(f,'subject'),school_during_holidays:on(f,'school_during_holidays'),presence:s(f,'presence'),routine:s(f,'routine'),driver:s(f,'driver'),driver_id:s(f,'driver_id')?Number(s(f,'driver_id')):null,driver_trip:s(f,'driver_trip'),pickup:s(f,'pickup'),pickup_id:s(f,'pickup_id')?Number(s(f,'pickup_id')):null,pickup_trip:s(f,'pickup_trip'),pickup_minutes:Number(s(f,'pickup_minutes')),travel_by_home:readHomeMinutes(f,homes,'travel'),preparation_by_home:readHomeMinutes(f,homes,'preparation')})})});return}
 if(extSection==='custody_tools'){const childId=extChild,live=()=>el.isConnected&&me===viewOwner&&viewEpoch===extViewEpoch&&extChild===childId&&extSection==='custody_tools';
    const [rules,series,linked,homes]=await Promise.all([planApi('/custody'+q),planApi('/series'+q),fam('/vacation-plans'+q),planApi('/homes'+q)]);
    if(!live())return;const holidays=series.filter(e=>e.kind==='holiday'&&e.repeat.frequency==='once');extHomes=homes;el.innerHTML=`<h2>${F('custody_tools')}</h2><button id="new-stay">${esc(F(homes.length?'new_custody':'new_home'))}</button>${extButton('preview-custody','preview_year')}${extButton('audit-custody','history_log')}${extButton('historical-context','custody_history_context')}${extButton('split-vacation','vacation_split')}${extButton('annual-vacation','vacation_annual')}${linked.map(v=>`<div class="note"><p>${esc(holidays.find(e=>e.id===v.event_id)?.title||String(v.event_id))} · ${F(v.needs_review?'vacation_review_needed':'vacation_linked')}</p>${holidays.some(e=>e.id===v.event_id)?`<button class="secondary" data-vacation-revise="${v.event_id}">${F('vacation_revise')}</button>`:`<p class="muted">${F('vacation_archived_review')}</p>`}</div>`).join('')}${rules.map(x=>`<p>${esc(ruleLabel(x,extHomes))} <button data-custody-edit="${x.id}">${F('Modifier')}</button> <button class="secondary" data-custody-copy="${x.id}">${esc(F('custody_copy'))}</button></p>`).join('')}<div id="custody-report"></div><section id="vacation-policies"></section><section id="transfer-rules"></section>`;$('#split-vacation').onclick=()=>vacationEditor(holidays,extHomes,extChild);$('#annual-vacation').onclick=()=>annualVacationEditor(holidays,extHomes,extChild,el);el.querySelectorAll('[data-vacation-revise]').forEach(button=>button.onclick=()=>vacationEditor(holidays,extHomes,extChild,linked.find(v=>v.event_id===Number(button.dataset.vacationRevise))));$('#preview-custody').onclick=async()=>{const r=await fam('/custody-preview'+q+'&first='+today+'&last='+dayPlus(today,364));$('#custody-report').innerHTML=r.map(x=>`<p>${esc(planClock(x.start))} – ${esc(planClock(x.end))} · ${esc(x.name||F(x.status))}</p>`).join('')};$('#audit-custody').onclick=async()=>{const result=await fam('/history'+q);if(live())el.querySelector('#custody-report').innerHTML=renderHistory(result,homes)};
    el.querySelector('#new-stay').onclick=()=>{
        if(homes.length)SetupGuide.stay(users.find(k=>k.id===childId),homes,live);
        else{planChild=childId;newHome();}
    };
    el.querySelector('#historical-context').onclick=()=>showForm(F('custody_history_context'),
        '<p class="full muted">'+esc(F('custody_history_help'))+'</p>'+extText('custody_history_at','','datetime-local','required'),
        async form=>{
            if(!live())return false;
            const editor=$('#editor'),raw=s(form,'custody_history_at'),at=new Date(raw);
            const pad=n=>String(n).padStart(2,'0');
            const local=Number.isFinite(at.getTime())?at.getFullYear()+'-'+pad(at.getMonth()+1)+'-'+pad(at.getDate())+'T'+pad(at.getHours())+':'+pad(at.getMinutes()):'';
            if(local!==raw||at.getTime()>Date.now())throw Error(F('custody_history_time'));
            const result=await fam('/custody-history-context?'+new URLSearchParams({child_id:childId,at:at.toISOString()}));
            if(!live()||!modal.open||$('#editor')!==editor)return false;
            modal.close();el.querySelector('#custody-report').innerHTML='<p>'+esc(planClock(result.at)+' · '+(result.name||F(result.status==='unknown'?'custody_history_unknown':result.status)))+'</p>'+
                (result.baseline?'<p class="muted">'+esc(F('custody_history_baseline')+' · '+planClock(result.baseline))+'</p>':'');
            return false;
        });el.querySelectorAll('[data-custody-edit]').forEach(x=>x.onclick=()=>editCustodyRule(Number(x.dataset.custodyEdit),el).catch(e=>toast(e.message)));el.querySelectorAll('[data-custody-copy]').forEach(x=>x.onclick=()=>copyCustodyRule(Number(x.dataset.custodyCopy),el).catch(e=>toast(e.message)));if(live())await Promise.all([renderTransferRules(el.querySelector('#transfer-rules'),childId,homes),renderAnnualPolicies(el.querySelector('#vacation-policies'),childId,homes)]);return}
 if(extSection==='catalog_edit'){const overrides=await fam('/catalog-overrides');const entries=[...catalog.tasks,...catalog.courses];el.innerHTML=`<h2>${F('catalog_edit')}</h2><input id="catalog-search" placeholder="${F('search')}"><div id="catalog-items">${entries.map((x,i)=>`<div class="task row" data-catalog-row="${i}">${iconArt(x)}<span class="grow">${esc(itemLabel(x))}</span><button data-catalog-edit="${i}">${F('Modifier')}</button></div>`).join('')}</div>`;$('#catalog-search').oninput=e=>el.querySelectorAll('[data-catalog-row]').forEach(x=>x.hidden=!x.textContent.toLowerCase().includes(e.target.value.toLowerCase()));el.querySelectorAll('[data-catalog-edit]').forEach(x=>x.onclick=()=>{const t=entries[Number(x.dataset.catalogEdit)],o=overrides[t.key]||t;showForm(F('catalog_edit'),labelFields(o.labels)+extText('color',o.color||'#229d78','color')+iconPicker(o.svg||'circle-check')+field('archived',F('Archiver'),check('archived',F('Archiver'),!!o.archived)),async f=>{await fam('/catalog-overrides/'+t.key,'PUT',{labels:Object.fromEntries(Object.keys(LANGS).map(k=>[k,s(f,k)]).filter(x=>x[1])),color:s(f,'color'),svg:s(f,'svg'),archived:on(f,'archived')});await loadCatalog();await applyCatalogOverrides()})});return}
 if(extSection==='templates'){const [templates,ts]=await Promise.all([fam('/templates'),api('/tasks')]);el.innerHTML=`<h2>${F('templates')}</h2>${extButton('new-template','new_template')}${templates.map(x=>`<p>${esc(x.name)} <button data-template="${x.id}">${F('apply_template')}</button></p>`).join('')}<section id="packing-template-library"></section><section id="structured-packing-library"></section>`;$('#new-template').onclick=()=>showForm(F('new_template'),extText('name')+field('tasks',F('Tâches'),ts.filter(t=>t.active&&!t.personal_owner).map(t=>check('t'+t.id,t.title,false)).join(''),true),f=>fam('/templates','POST',{name:s(f,'name'),task_ids:ts.filter(t=>on(f,'t'+t.id)).map(t=>t.id)}));el.querySelectorAll('[data-template]').forEach(x=>x.onclick=()=>showForm(F('apply_template'),extText('start',today,'date'),f=>fam('/templates/'+x.dataset.template+'/apply','POST',{child_ids:[extChild],start:s(f,'start')})));await renderPackingTemplateLibrary(el.querySelector('#packing-template-library'));await renderStructuredPacking(el.querySelector('#structured-packing-library'));return}
 if(extSection==='integrations'){const [feeds,tokens]=await Promise.all([api('/integrations/feeds'),api('/integrations/tokens')]);el.innerHTML=`<h2>${F('integrations')}</h2><p>${F('integration_privacy')}</p>${extButton('new-feed','new_feed')}${feeds.map(x=>`<div class="note"><b>${esc(x.name)}</b><p>${esc(x.last_success||'')} ${esc(x.error||'')}</p><button data-feed-sync="${x.id}" ${x.enabled?'':'disabled'}>${F('sync_now')}</button><button data-feed-delete="${x.id}">${F('Supprimer')}</button></div>`).join('')}<h3>Home Assistant / REST API</h3>${extButton('new-token','new_token')}${tokens.map(x=>`<p>${esc(x.name)} <button data-token-delete="${esc(x.id)}">${F('Supprimer')}</button></p>`).join('')}`;$('#new-feed').onclick=()=>showForm(F('new_feed'),extText('name')+extText('feed_url','','password','required'),f=>api('/integrations/feeds','POST',{child_id:extChild,name:s(f,'name'),url:s(f,'feed_url')}));$('#new-token').onclick=()=>showForm(F('new_token'),extText('name'),async f=>{const r=await api('/integrations/tokens','POST',{child_id:extChild,name:s(f,'name')});setTimeout(()=>{showForm(F('new_token'),extLines('token',r.token)+`<p>${F('token_once')}</p>`,()=>Promise.resolve())},0)});for(const [attr,path,method] of [['feed-sync','feeds','POST'],['feed-delete','feeds','DELETE'],['token-delete','tokens','DELETE']])el.querySelectorAll('[data-'+attr+']').forEach(x=>x.onclick=async()=>{await api('/integrations/'+path+'/'+x.getAttribute('data-'+attr)+(attr==='feed-sync'?'/sync':''),method);render()});return}
 if(extSection==='coparents'){await showCoparents(el,q);return}
}
async function showCoparents(element,query){
    const [grants,homes]=await Promise.all([fam('/coparents'),planApi('/homes'+query)]);
    element.innerHTML=`<h2>${F('coparents')}</h2><p>${F('scoped_access')}</p>
      <button id="new-coparent" ${homes.length?'':'disabled'}>${F('new_coparent')}</button>
      ${grants.map((grant,i)=>`<div class="task row"><span class="grow">${esc(grant.name)} ·
        ${esc(users.find(user=>user.id===grant.child_id)?.name)} · ${F(grant.can_edit?'home_edit_access':'read_only')}</span>
        <button data-toggle-grant="${i}" class="secondary">${F(grant.can_edit?'remove_edit_grant':'add_edit_grant')}</button>
        <button data-revoke-parent="${grant.parent_id}" class="danger">${F('Supprimer')}</button></div>`).join('')}`;
    $('#new-coparent').onclick=()=>{
        showForm(F('new_coparent'),
        extText('name','','text','required maxlength="60"')+extText('username','','text','required minlength="3" maxlength="40"')+
        extText('password','','password','minlength="12" maxlength="128" autocomplete="new-password" required')+
        extSelect('home_id',homes.map(home=>[home.id,home.name]),homes[0]?.id)+
        field('can_edit',F('add_edit_grant'),check('can_edit',F('add_edit_grant'),false)),
        form=>fam('/coparents','POST',{
            username:s(form,'username'),name:s(form,'name'),password:s(form,'password'),
            grants:[{child_id:extChild,home_id:Number(s(form,'home_id')),can_edit:on(form,'can_edit')}]
        })
        );
        suggestLogin();
    };
    element.querySelectorAll('[data-toggle-grant]').forEach(button=>button.onclick=async()=>{
        const selected=grants[Number(button.dataset.toggleGrant)];
        try{
            await fam('/coparents/'+selected.parent_id+'/grants','PUT',{grants:grants
                .filter(grant=>grant.parent_id===selected.parent_id)
                .map(grant=>({child_id:grant.child_id,home_id:grant.home_id,
                    can_edit:grant===selected?!grant.can_edit:Boolean(grant.can_edit)}))});
            render();
        }catch(error){toast(error.message)}
    });
    element.querySelectorAll('[data-revoke-parent]').forEach(button=>button.onclick=async()=>{
        if(!await confirmAction(button,F('confirm_remove'),F('Révoquer'),true))return;
        try{
            await fam('/coparents/'+button.dataset.revokeParent,'DELETE');
            render();
        }catch(error){toast(error.message)}
    });
}

function openSchoolProfile(profile){
    const value=profile?.data||{},child=extChild;
    const sources=[['','—'],...Object.entries(schoolAuthority).map(([id,a])=>[id,a[2]]),
        ['france','France · Éducation nationale'],['openholidays','OpenHolidays']];
    const zones=[['','—'],['A','Zone A'],['B','Zone B'],['C','Zone C'],['Corse','Corse']];
    const start=(Number(today.slice(0,4))-(today.slice(5)<'09-01'?1:0))+'-09-01';
    showForm(F('school_online'),extSelect('source',sources,value.source||'')+
        field('zone','France',select('zone',zones,value.source==='france'?value.group:''))+
        schoolLocationFields(value.source==='openholidays'?value:{})+
        '<details class="full school-settings" '+(profile?'open':'')+'><summary>'+esc(F('Paramètres'))+'</summary>'+
        planInput('start',value.first||start,'date','required')+
        planInput('until',value.last||dayPlus(start,364),'date','required')+
        extText('timezone',value.timezone||'Europe/Brussels','text','required')+
        check('rolling',F('rolling_school_year'),value.rolling??true)+'</details>'+
        check('enabled',F('enabled'),value.enabled??true),
        form=>{
            const source=s(form,'source'),other=source==='openholidays',france=source==='france';
            return fam('/school-profile','PUT',{
                child_id:child,source,country:other?s(form,'country'):france?'FR':'BE',
                group:other?s(form,'group'):france?s(form,'zone'):schoolAuthority[source][1],
                subdivision:other?s(form,'subdivision'):'',kind:other?s(form,'kind'):'holiday',
                first:s(form,'start'),last:s(form,'until'),timezone:s(form,'timezone'),
                language:providerLanguage(),enabled:on(form,'enabled'),rolling:on(form,'rolling')
            });
        });
    const editor=$('#editor'),{source,zone,timezone}=editor.elements,location=editor.querySelector('.school-location');
    bindSchoolLocation(editor);
    source.required=true;
    function pick(){
        const france=source.value==='france';
        zone.parentElement.hidden=!france;zone.required=france;
        location.hidden=source.value!=='openholidays';
        location.querySelectorAll('select').forEach(item=>item.disabled=location.hidden);
    }
    source.onchange=()=>{
        pick();
        if(source.value==='france')timezone.value='Europe/Paris';
        else if(schoolAuthority[source.value])timezone.value='Europe/Brussels';
    };
    pick();
}

async function showSchoolSync(element,query){
    const profiles=await fam('/school-profiles'+query);
    element.innerHTML=`<h2>${F('school_sync')}</h2><button id="school-quick">${esc(F('school_online'))}</button>${schoolLocalChoices('tools')}<div class="actions">${extButton('profile','Paramètres')}</div>
      ${profiles.map(profile=>`<article class="note"><h3>${esc(schoolProfileLabel(profile.data))}</h3>
        <p>${esc(fmt(profile.window.first))} → ${esc(fmt(profile.window.last))} · ${F('coverage_unknown')}</p>
        <p class="muted">${profile.last_success?esc(new Date(profile.last_success).toLocaleString(language)):'—'}
          ${profile.error?esc(F(profile.error)):''}</p>
        <div class="actions"><button class="secondary" data-profile="${profile.id}">${F('Modifier')}</button>
        <button data-school="${profile.id}" ${profile.enabled?'':'disabled'}>${F('sync_now')}</button>
        <button class="secondary" data-school-force="${profile.id}" ${profile.enabled?'':'disabled'}>${F('school_force_sync')}</button>
        <button class="secondary" data-changes="${profile.id}">${F('changes')}</button></div></article>`).join('')}
      <p class="muted">OpenHolidays API · ODbL</p><div id="school-changes" aria-live="polite"></div>`;
    await showManualHolidays(element,extChild);
    $('#school-quick').onclick=()=>chooseSchool(extChild);
    $('#profile').onclick=()=>openSchoolProfile();
    element.querySelectorAll('[data-profile]').forEach(button=>button.onclick=()=>{
        openSchoolProfile(profiles.find(profile=>profile.id===Number(button.dataset.profile)));
    });
    element.querySelectorAll('[data-school]').forEach(button=>button.onclick=async()=>{
        button.disabled=true;
        try{
            const result=await fam('/school-profile/'+button.dataset.school+'/sync','POST');
            toast(result.error?F(result.error):F('synced'));
            await showSchoolSync(element,query);
        }catch(error){toast(error.message)}
        finally{button.disabled=false}
    });
    element.querySelectorAll('[data-school-force]').forEach(button=>button.onclick=async()=>{
        button.disabled=true;
        try{
            const result=await fam('/school-profile/'+button.dataset.schoolForce+'/sync?force=true','POST');
            toast(result.error?F(result.error):F('synced'));
            await showSchoolSync(element,query);
        }catch(error){toast(error.message)}
        finally{button.disabled=false}
    });
    element.querySelectorAll('[data-changes]').forEach(button=>button.onclick=async()=>{
        const path='/school-profile/'+button.dataset.changes+'/changes';
        try{
            const pending=(await fam(path)).filter(change=>!change.ack);
            const target=$('#school-changes');
            target.innerHTML=`<h3>${F('changes')}</h3>${pending.length?'':`<p>${F('school_no_changes')}</p>`}
              ${pending.map(change=>{
                const detail=JSON.parse(change.detail);
                const range=source=>source?`${esc(source.startDate)} → ${esc(source.endDate)}`:'—';
                return `<article class="note"><p>${detail.missing?esc(F('school_source_missing')):
                    `${range(detail.old)} · ${range(detail.new)}`}</p>
                    <div class="actions"><button class="secondary" data-ack="${change.id}">${F('school_keep_local')}</button>
                    <button data-review-holiday="${change.id}">${F('school_review_change')}</button></div></article>`;
              }).join('')}`;
            target.querySelectorAll('[data-review-holiday]').forEach(action=>action.onclick=async()=>{
                try{
                    const endpoint=path+'/'+action.dataset.reviewHoliday;
                    const preview=await fam(endpoint+'/preview');
                    const range=event=>event?event.repeat.start+' → '+dayPlus(event.repeat.start,event.end_day_offset-1):'—';
                    const message=F('school_change_confirm')+'\n'+range(preview.old)+' → '+range(preview.new)+'\n'+
                        F('school_custody_affected')+': '+preview.affected_custody.length+'\n'+
                        F('school_stays_affected')+': '+preview.affected_stays.length+'\n'+F('school_rules_unchanged');
                    if(!await confirmAction(action,message,F('Enregistrer')))return;
                    await fam(endpoint+'/accept','POST',{revision:preview.revision});
                    action.closest('article').remove();
                    toast(F('saved'));
                }catch(error){toast(error.message)}
            });
            target.querySelectorAll('[data-ack]').forEach(action=>action.onclick=async()=>{
                try{
                    await fam(path+'/'+action.dataset.ack,'PUT');
                    action.closest('article').remove();
                    toast(F('saved'));
                }catch(error){toast(error.message)}
            });
        }catch(error){toast(error.message)}
    });
}

async function applyCatalogOverrides(){
    if(me?.scoped)return;
    try{
        await loadCatalog();
        const [ov,custom]=await Promise.all([fam('/catalog-overrides'),planApi('/catalog')]);
        for(const group of ['tasks','courses'])catalog[group]=catalog[group].map(t=>({...t,...(ov[t.key]||{}),labels:{...t.labels,...(ov[t.key]?.labels||{})}}));
        for(const c of custom){
            const group=c.kind==='task'?'tasks':c.kind==='subject'?'courses':null;
            if(group)catalog[group].push({...c,key:'custom:'+c.id,svg:c.icon,icon:'',category:group==='tasks'?'custom':'courses'});
        }
    }catch{}
}
function showDocuments(element){
    element.innerHTML=`<h2>${F('documents')}</h2>
      <label for="document-file">${F('document_file')}</label>
      <input id="document-file" type="file" accept=".ics,.csv,.txt,.xlsx,.docx,.pdf,image/*">
      <label for="ocr-lang">${F('ocr_language')}</label>
      <select id="ocr-lang"><option value="fra">Français</option><option value="eng">English</option>
      <option value="nld">Nederlands</option><option value="deu">Deutsch</option></select>
      <div class="actions">${extButton('doc-preview','preview')}${extButton('doc-scan','ocr_scanned_pdf')}
      ${extButton('doc-text','parse_text')}${extButton('doc-grid','ocr_timetable')}</div>
      <label for="doc-output">${F('document_preview_text')}</label>
      <textarea id="doc-output" rows="9" placeholder="title,date,start,end&#10;${esc(F('activity'))},${today},16:00,17:00"></textarea><div class="note"><p>${F('timetable_grid_help')}</p><div class="fields">${extText('tt_monday',dayPlus(today,(7-new Date(today+'T12:00:00Z').getUTCDay()+1)%7),'date')}${extText('tt_until',dayPlus(today,120),'date')}${extSelect('tt_interval',[[1,F('weekly')],[2,F('timetable_alternate')]],1)}${extText('tt_timezone',SetupGuide.zone())}</div>${extButton('doc-grid-preview','timetable_preview')}</div><div id="doc-result" aria-live="polite"></div>`;
    timeZoneChoices(element);
    const target=$('#doc-result');
    const output=$('#doc-output');
    let revision=0;
    function review(result,child){
        const {events,text}=result;
        if(text)output.value=text;
        target.innerHTML=`<p>${events.length} ${F('series')}</p>${events.map(event=>
            `<p>${esc(event.title)} · ${esc(event.repeat.start)} ${esc(event.start_time)}</p>`).join('')}
            ${events.length?extButton('doc-confirm','confirm_import'):''}`;
        if(events.length)$('#doc-confirm').onclick=async()=>{
            if(!await confirmAction($('#doc-confirm'),F('confirm_import'),F('confirm_import')))return;
            try{
                await planApi('/import/confirm','POST',{child_id:child,events});
                toast(F('saved'));
                render();
            }catch(error){toast(error.message)}
        };
    }
    function getFile(){
        const file=$('#document-file').files[0];
        if(!file||file.size>5_000_000)throw Error(F('file_limit'));
        return file;
    }
    function run(action){
        return async event=>{
            const button=event.currentTarget;
            const current=++revision;
            button.disabled=true;
            target.textContent=F('document_processing');
            try{
                const result=await action();
                if(current!==revision||!target.isConnected)return;
                if(typeof result==='string'){
                    output.value=result;
                    target.textContent=F('document_review_text');
                }else review(result.value,result.child);
            }catch(error){if(current===revision)target.textContent=error.message}
            finally{button.disabled=false}
        };
    }
    $('#document-file').onchange=()=>{
        ++revision;
        output.value='';
        target.replaceChildren();
    };
    output.oninput=()=>$('#doc-confirm')?.remove();
    $('#doc-preview').onclick=run(async()=>{
        const file=getFile();
        if(file.type.startsWith('image/'))return localOCR(file,$('#ocr-lang').value);
        const ext=file.name.split('.').pop().toLowerCase();
        const data=new Uint8Array(await file.arrayBuffer());
        let binary='';
        for(let i=0;i<data.length;i+=16384)binary+=String.fromCharCode(...data.slice(i,i+16384));
        const child=extChild;
        const value=await fam('/import/preview','POST',{
            child_id:child,format:['csv','txt'].includes(ext)?'text':ext,content:btoa(binary)
        });
        return {value,child};
    });
    $('#doc-scan').onclick=run(()=>{
        const file=getFile();
        if(!file.name.toLowerCase().endsWith('.pdf'))throw Error(F('pdf_file_required'));
        return localPdfOCR(file,$('#ocr-lang').value);
    });
    $('#doc-grid').onclick=run(async()=>{
        const file=getFile(),lang=$('#ocr-lang').value;
        const tsv=file.type.startsWith('image/')?await localOCR(file,lang,true):await localPdfOCR(file,lang,true);
        try{return timetableGrid(tsv)}catch(error){throw Error(F(error.message))}
    });
    $('#doc-grid-preview').onclick=run(async()=>{
        const child=extChild;
        const value=await fam('/timetable/preview','POST',{child_id:child,content:output.value,week_start:$('#f-tt_monday').value,
            until:$('#f-tt_until').value,interval:Number($('#f-tt_interval').value),timezone:$('#f-tt_timezone').value});
        return {value,child};
    });
    $('#doc-text').onclick=run(async()=>{
        const child=extChild;
        const value=await planApi('/import/csv/preview','POST',{child_id:child,content:output.value});
        return {value,child};
    });
}

let ocrLibrary;
async function createOCRWorker(lang){
    if(!window.Tesseract){
        ocrLibrary ||= new Promise((resolve,reject)=>{
            const script=document.createElement('script');
            script.src='/static/vendor/tesseract/tesseract.min.js';
            script.onload=resolve;
            script.onerror=()=>{script.remove();ocrLibrary=null;reject(Error(F('ocr_unavailable')))};
            document.head.appendChild(script);
        });
        await ocrLibrary;
    }
    return Tesseract.createWorker(lang,1,{
        workerPath:'/static/vendor/tesseract/worker.min.js',corePath:'/static/vendor/tesseract/core',
        langPath:'/static/vendor/tesseract/lang',workerBlobURL:false,cacheMethod:'none'
    });
}

async function localOCR(file,lang,geometry=false){
    const worker=await createOCRWorker(lang);
    try{const result=await worker.recognize(file,geometry?{tessedit_pageseg_mode:11}:{},geometry?{tsv:true,text:true}:{text:true});return geometry?result.data.tsv:result.data.text}
    finally{await worker.terminate()}
}

async function localPdfOCR(file,lang,geometry=false){
    const pdf=await import('/static/vendor/tesseract/pdf/pdf.min.mjs');
    pdf.GlobalWorkerOptions.workerSrc='/static/vendor/tesseract/pdf/pdf.worker.min.mjs';
    const loading=pdf.getDocument({
        data:new Uint8Array(await file.arrayBuffer()),isEvalSupported:false,useWasm:false,
        stopAtErrors:true,maxImageSize:16_000_000,
    });
    let worker;
    try{
        const document=await loading.promise;
        if(document.numPages>5)throw Error(F('ocr_pdf_page_limit'));
        if(geometry&&document.numPages!==1)throw Error(F('timetable_single_page'));
        worker=await createOCRWorker(lang);
        const output=[];
        for(let i=1;i<=document.numPages;i++){
            const page=await document.getPage(i);
            const natural=page.getViewport({scale:1});
            const viewport=page.getViewport({scale:Math.min(2.4,1800/natural.width,1800/natural.height)});
            const canvas=window.document.createElement('canvas');
            canvas.width=Math.ceil(viewport.width);
            canvas.height=Math.ceil(viewport.height);
            try{
                await page.render({canvas,viewport}).promise;
                const result=await worker.recognize(canvas,geometry?{tessedit_pageseg_mode:11}:{},geometry?{tsv:true,text:true}:{text:true});
                output.push(geometry?result.data.tsv:result.data.text);
            }finally{
                canvas.width=0;
                canvas.height=0;
                page.cleanup();
            }
        }
        return output.join('\n');
    }finally{
        try{await worker?.terminate()}
        finally{await loading.destroy()}
    }
}
async function editFreeText(kind,id,view,section){
    const owner=me,epoch=extViewEpoch,childId=extChild;
    const live=()=>me===owner&&view.isConnected&&extViewEpoch===epoch&&extChild===childId&&extSection===section;
    try{
        const path='/free-text/'+kind+'/'+id,state=await fam(path);
        if(!live()||modal.open)return;
        showFreeTextEditor(path,state,live,kind==='event'?120:1000,kind==='event'?'title':'body');
    }catch(error){if(live())toast(error.message)}
}
function showFreeTextEditor(path,state,live,maxLength,label){
        showForm(F('task_text_variants'),
            '<p class="full muted">'+esc(F('task_text_help'))+'</p>'+field('variant_language',tr('Langue'),select('variant_language',languageChoices(),language))+
            '<p class="full muted">'+esc(state.original)+'</p>'+
            field('variant_text',F(label),'<textarea id="f-variant_text" name="variant_text" maxlength="'+maxLength+'" rows="3"></textarea>',true)+
            '<p class="full muted" id="variant-source-warning" role="status" hidden>'+esc(F('task_text_stale'))+'</p>',
            f=>live()?fam(path+'/'+encodeURIComponent(s(f,'variant_language')),'PUT',{revision:state.revision,text:s(f,'variant_text')}):false);
        const form=$('#editor'),choice=form.querySelector('#f-variant_language');
        const load=()=>{
            const variant=state.variants[choice.value]||{};
            form.querySelector('#f-variant_text').value=variant.text||'';
            form.querySelector('#variant-source-warning').hidden=!variant.source||variant.source===state.source;
        };
        choice.onchange=load;load();
}
async function editTaskText(id,view){
    const owner=me,epoch=extViewEpoch,childId=extChild;
    const live=()=>me===owner&&view.isConnected&&extViewEpoch===epoch&&extChild===childId&&extSection==='advanced_tasks';
    try{
        const state=await fam('/task-text/'+id);
        if(!live()||modal.open)return;
        const original=state.original;
        showForm(F('task_text_variants'),
            '<p class="full muted">'+esc(F('task_text_help'))+'</p>'+field('variant_language',tr('Langue'),select('variant_language',languageChoices(),language))+
            '<p class="full muted">'+esc(original.title)+' · '+esc(original.description)+'</p>'+
            field('variant_title',F('title'),input('variant_title','','text','maxlength="120"'),true)+
            field('variant_description',F('task_text_description'),'<textarea id="f-variant_description" name="variant_description" maxlength="1000" rows="3"></textarea>',true)+
            original.steps.map((step,i)=>field('variant_step_'+i,step,input('variant_step_'+i,'','text','maxlength="100"'),true)).join('')+
            '<p class="full muted" id="variant-source-warning" role="status" hidden>'+esc(F('task_text_stale'))+'</p>',
            f=>{
                if(!live())return false;
                const lang=s(f,'variant_language');
                const steps=Object.fromEntries(original.steps.map((step,i)=>[step,s(f,'variant_step_'+i)]).filter(x=>x[1]));
                return fam('/task-text/'+id+'/'+encodeURIComponent(lang),'PUT',{revision:state.revision,title:s(f,'variant_title'),description:s(f,'variant_description'),steps});
            });
        const form=$('#editor'),choice=form.querySelector('#f-variant_language');
        const load=()=>{
            const variant=state.variants[choice.value]||{};
            form.querySelector('#f-variant_title').value=variant.title||'';
            form.querySelector('#f-variant_description').value=variant.description||'';
            original.steps.forEach((step,i)=>form.querySelector('#f-variant_step_'+i).value=Object.hasOwn(variant.steps||{},step)?variant.steps[step]:'');
            form.querySelector('#variant-source-warning').hidden=!variant.source||variant.source===state.source;
        };
        choice.onchange=load;load();
    }catch(error){if(live())toast(error.message)}
}
async function attachSteps(v){
    if(me.role!=='child'||v.day!==today)return;
    for(const o of v.items){
        if(o.completed_at)continue;
        const toggle=main.querySelector('[data-action="toggle"][data-id="'+o.id+'"]');
        if(!toggle)continue;
        // Older local servers may still require the per-occurrence read.
        const steps=o.steps??await fam('/steps/'+o.id);
        if(!steps.length)continue;
        const box=document.createElement('div');
        box.className='substeps';
        box.id='steps-'+o.id;
        box.innerHTML=steps.map((s,i)=>`<label class="plan-pack"><input type="checkbox" data-step="${i}" ${s.done?'checked':''}>${esc(taskStep(o,s.step))}</label>`).join('');
        toggle.closest('.task').after(box);
        const hint=document.createElement('span');
        hint.className='small muted';
        hint.id='steps-hint-'+o.id;
        hint.textContent=tr('Complete the checklist first');
        box.prepend(hint);
        toggle.setAttribute('aria-describedby',hint.id);
        const inputs=Array.from(box.querySelectorAll('[data-step]'));
        const update=()=>{
            toggle.disabled=inputs.some(input=>input.disabled||!input.checked);
            hint.hidden=!toggle.disabled;
        };
        update();
        inputs.forEach((input,i)=>input.onchange=async()=>{
            input.disabled=true;
            update();
            try{
                await fam('/steps/'+o.id,'PUT',{step:steps[i].step,done:input.checked});
            }catch(error){
                if(!error.stale&&input.isConnected)toast(error.message);
                input.checked=!input.checked;
            }finally{
                input.disabled=false;
                update();
            }
        });
    }
}
// Fixed local artwork only. Labels belong to the family and remain plain text.
const packingArt={
    swimsuit:'<path fill="#fc7866" d="M17 5h8c0 17 14 17 14 0h8c-2 12-1 17 5 21l-4 18q-10 2-12 14h-8q-2-12-12-14l-4-18c6-4 7-9 5-21Z"/><path fill="#ffda58" d="m13 30 37 6-1 7-34-6Z"/><path stroke="white" d="m29 23 3 3 3-3"/>',
    goggles:'<path d="M5 32V21Q32 5 59 21v11" stroke-width="5"/><path stroke="#ffb452" stroke-width="6" d="M22 30q10-6 20 0"/><path fill="#62d1e8" stroke-width="4" d="M5 30q0-6 6-6h10q7 0 7 7c0 20-23 18-23 6Zm54 0q0-6-6-6H43q-7 0-7 7c0 20 23 18 23 6Z"/><path stroke="white" d="m12 35 5-5m26 5 5-5"/>',
    towel:'<path fill="#7bcbbe" d="M13 14Q13 7 20 7h27q8 0 8 8v32H13Z"/><path fill="#ffb944" d="M12 14q0-7 7-7h27q-6 0-6 7v40H12Z"/><path fill="white" d="M12 36h28v8H12Z"/><path d="M15 54v5m7-5v5m8-5v5m7-5v5M47 13v26"/>',
    swimcap:'<path fill="#ac96ef" d="M5 40C3 1 61 1 59 40v5Q32 58 5 45Z"/><path fill="#ffd367" d="M5 38q27 12 54 0v7Q32 58 5 45Z"/><path stroke="white" stroke-width="4" d="M15 28q3-7 10-9"/>',
    hat:'<circle cx="32" cy="10" r="7" fill="#ffbf52"/><path fill="#73c9db" d="M11 46q0-30 21-30t21 30Z"/><path d="M24 39q0-14 8-23 8 9 8 23"/><rect x="7" y="39" width="50" height="15" rx="5" fill="#ffae49"/>',
    glasses:'<path d="M6 32 11 13h6m41 19-5-19h-6M27 32q5-6 10 0"/><g fill="#b9e8ff" stroke-width="4"><circle cx="16" cy="36" r="11"/><circle cx="48" cy="36" r="11"/></g>',
    shirt:'<path fill="#71cbe8" d="m21 7-17 9 5 14 7-3v29h32V27l7 3 5-14-17-9q-11 13-22 0Z"/><path fill="#fff" d="M21 7h22q-11 17-22 0Z"/><path d="M17 46h30" stroke-width="6" stroke="white"/>',
    pencilcase:'<path fill="#ffb940" d="m18 30-7-17 1-9 8 6 8 18Z"/><path fill="#5ed5ca" d="m30 30 3-20 6-7 4 9-4 18Z"/><path fill="#b794f7" d="m41 28 8-15 8 4-6 14Z"/><rect x="4" y="24" width="56" height="32" rx="8" fill="#ff896f"/><path fill="white" d="M5 31h54v6H5Z"/><rect x="39" y="33" width="8" height="13" rx="3" fill="#ffe479"/>',
    pencil:'<path fill="#ffd253" d="M7 56l5-17L47 4l13 13-35 35Z"/><path fill="#ff8976" d="m39 12 8-8 13 13-8 8Z"/><path fill="#ffecd0" d="m7 56 5-17 13 13Z"/><path d="m21 42 21-21M10 50l4 4"/>',
    lunch:'<rect x="5" y="18" width="54" height="37" rx="8" fill="#ffbb54"/><path d="M22 18v-5q0-5 5-5h10q5 0 5 5v5"/><rect x="5" y="18" width="54" height="16" rx="6" fill="#7bd3ba"/><rect x="25" y="29" width="14" height="12" rx="3" fill="white"/>',
    shoes:'<path fill="#fa846a" d="M6 19q10 8 20-4l14 14q4 4 14 6 6 2 6 9v6H6Z"/><path fill="#fff" d="M6 41h54v10H6Z"/><path stroke="white" d="m23 29 6-6m1 12 6-6"/>',
    ball:'<circle cx="32" cy="32" r="28" fill="#fff"/><path fill="#275b76" d="m32 20 12 9-5 13H25l-5-13ZM23 6l9 5 9-5M4 28l7 4 1 10-6 1m54-15-7 4-1 10 6 1M14 53l6-3 10 8M50 53l-6-3-10 8"/><path d="M32 10v10M11 32l9-3m24 0 9 3M20 50l5-8m19 8-5-8"/>',
    bear:'<g fill="#db995c"><circle cx="14" cy="14" r="9"/><circle cx="50" cy="14" r="9"/><circle cx="32" cy="33" r="25"/></g><ellipse cx="32" cy="42" rx="13" ry="10" fill="#fff0ca"/><path stroke-width="5" d="M21 28v1m22-1v1M30 39h4"/><path d="m32 40 0 4"/>'
};
// Match whole words across languages, including when a parent and child use
// different languages. Longer phrases take priority over single words.
const packingNames={
    swimsuit:'maillot de bain|maillots de bain|costume de bain|swimsuit|swimming costume|swimming trunks|swim trunks|swimwear|badpak|zwembroek|zwempak|badeanzug|badehose|bañador|costume da bagno|fato de banho|banyador|banador|strój kąpielowy|plavky|baddräkt|badedrakt|badedragt|uimapuku|ujumistrikoo|peldkostīms|maudymosi kostiumėlis|fürdőruha|μαγιό|costum de baie|kopalke|kupaći kostim|купальник|купаћи костим|костим за капење|бански|mayo|rroba banje|kostum tal-għawm|buedbox',
    goggles:'lunettes de piscine|lunettes de natation|lunettes de bain|goggles|swimming goggles|zwembril|schwimmbrille|gafas de natación|occhialini|óculos de natação|ulleres de natació|lentes de natación|okulary pływackie|plavecké brýle|plavecké okuliare|simglasögon|svømmebriller|uimalasit|ujumisprillid|peldbrilles|plaukimo akiniai|úszószemüveg|γυαλιά κολύμβησης|ochelari de înot|plavalna očala|naočale za plivanje|наочаре за пливање|очки для плавания|окуляри для плавання|очила за пливање|очила за плуване|yüzücü gözlüğü|syze noti|nuċċali tal-għawm|schwammbrëll',
    swimcap:'bonnet de bain|bonnet de piscine|bonnet de natation|swim cap|swimming cap|badmuts|zwemmuts|badekappe|schwimmkappe|gorro de natación|cuffia da nuoto|touca de natação|casquet de bany|czepek|plavecká čepice|plavecká čiapka|badmössa|badehette|badehætte|uimalakki|ujumismüts|peldcepure|plaukimo kepuraitė|úszósapka|σκουφάκι κολύμβησης|cască de înot|plavalna kapa|kapa za plivanje|капа за пливање|шапочка для плавания|шапочка для плавання|шапка за плуване|yüzücü bonesi|kapuç noti|beritta tal-għawm|schwammkap',
    towel:'serviette|serviettes|essuie|essuies|drap de bain|towel|towels|handdoek|handdoeken|badlaken|handtuch|handtücher|badetuch|toalla|tovallola|asciugamano|toalha|ręcznik|ručník|uterák|handduk|håndkle|håndklæde|pyyhe|rätik|dvielis|rankšluostis|törölköző|πετσέτα|prosop|brisača|ručnik|peškir|пешкир|крпа|полотенце|рушник|кърпа|havlu|peshqir|xugaman|handduch',
    bottle:'gourde|gourdes|bouteille|bidon|bottle|water bottle|waterbottle|drinkfles|waterfles|drinkbus|trinkflasche|wasserflasche|flasche|botella|ampolla|borraccia|garrafa|butelka|láhev|fľaša|vattenflaska|vannflaske|drikkedunk|juomapullo|veepudel|ūdens pudele|gertuvė|kulacs|παγούρι|sticlă|steklenica|boca|flaša|флаша|бутылка|пляшка|бутилка|matara|shishe|flixkun|drénkfläsch',
    homework:'livre|livres|cahier|cahiers|agenda|manuel|classeur|book|books|notebook|boek|schrift|buch|heft|libro|livro|llibre|książka|kniha|bok|bog|kirja|raamat|grāmata|knyga|könyv|βιβλίο|carte de școală|knjiga|книга|књига|kitap|libër|ktieb',
    pencilcase:'plumier|trousse|pencil case|pencilcase|pennenzak|etui|mäppchen|federmäppchen|estuche|astuccio|estojo|piórnik',
    pencil:'crayon|crayons|stylo|pencil|pencils|pen|potlood|bleistift|lápiz|matita|lápis',
    lunch:'boîte à tartines|boîte à goûter|tartines|goûter|collation|lunch|lunchbox|lunch box|snack|brooddoos|broodtrommel|brotdose|pausenbrot|merienda|merenda',
    shoes:'chaussures|baskets|bottes|sandales|shoes|trainers|sneakers|boots|schoenen|sportschoenen|schuhe|turnschuhe|zapatos|scarpe|sapatos',
    ball:'ballon|balle|ball|football|soccer ball|bal|voetbal|fußball|pelota|pallone|bola',
    shirt:'maillot|tee shirt|t shirt|tshirt|pull|vêtements|tenue|shirt|clothes|sweater|kleding|trui|kleidung|pullover|camiseta|maglietta',
    bear:'doudou|peluche|nounours|teddy|teddy bear|soft toy|knuffel|knuffelbeer|kuscheltier|teddybär',
    glasses:'lunettes|glasses|bril|brille',
    hat:'bonnet|casquette|chapeau|hat|cap|muts|mütze|hut',
    bag:'trousse de toilette|trousse de secours|trousse de soins|trousse de voyage|trousse a pharmacie|trousse de premiers secours'
};
function packingWords(text){
    return text.toLowerCase().normalize('NFD').replace(/\p{M}/gu,'').replace(/[^\p{L}\p{N}]+/gu,' ').trim();
}
let packingLookup;
function packingPicture(name,swimming){
    const words=packingWords(name).replace(/^\d+\s*(?:x )?/,'').replace(/^(?:ma|mon|mes|le|la|les|my|mein|meine|mijn) /,'');
    if(swimming){
        if(/^bonnet\b/.test(words)&&!/(laine|hiver|polaire|ski)/.test(words))return 'swimcap';
        if(/^lunettes\b/.test(words)&&!/(vue|soleil|ski)/.test(words))return 'goggles';
        if(/^maillot\b/.test(words)&&!/(foot|sport|equipe)/.test(words))return 'swimsuit';
    }
    if(!packingLookup)packingLookup=new Map(Object.entries(packingNames).flatMap(([key,names])=>
        names.split('|').map(name=>[packingWords(name),key])));
    let phrase=words;
    while(phrase){
        if(packingLookup.has(phrase))return packingLookup.get(phrase);
        const end=phrase.lastIndexOf(' ');
        if(end<0)break;
        phrase=phrase.slice(0,end);
    }
    return 'bag';
}
function packingIcon(name,swimming){
    const key=packingPicture(name,swimming);
    return '<svg class="bag-picture" aria-hidden="true" focusable="false" viewBox="0 0 64 64" fill="none" stroke="#1b4051" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round">'+
        (packingArt[key]||pictures[key])+'</svg>';
}
// The two kinds of checks are independent, even when their labels match.
// Identify a recurring activity by its own occurrence day, not the family date.
function bagItems(event,list,saved){
    function item(line,structured){
        const queued=saved&&line.grant?saved.queue.find(x=>x.grant===line.grant):null;
        let editable=structured?list.editable:true;
        if(saved){
            const conflict=saved.conflicts.some(op=>structured?OfflineWindow.structuredConflict(op,list,line):
                OfflineWindow.packingConflict(op,event,line));
            editable=structured?OfflineWindow.structuredEditable(list,line,queued,conflict,today):
                !!line.grant&&(!queued||queued.sent===false)&&!conflict&&event.day<=dayPlus(today,1);
        }
        const label=structured?line.quantity+' × '+line.name+(line.category?' · '+line.category:''):line.name;
        return {line,structured,editable,label,checked:queued?.checked??line.checked};
    }
    return [...event.material.map(line=>item(line,false)),...(list?.lines||[]).map(line=>item(line,true))];
}
function mountDepartureBag(slot,event,list,previous,saved=null){
    const owner=me,items=bagItems(event,list,saved);
    if(!items.length)return;
    const key=[owner.id,event.id,event.day].join('/');
    const open=previous?.open&&previous.dataset.bag===key;
    const {done,total}=packingProgress(items);
    const illustrated=document.body.dataset.profile==='5-7';
    const swimming=illustrated&&/\b(piscine|natation|baignade|swim|swimming|pool|zwemmen|zwembad|schwimmen|schwimmbad)\b/.test(
        packingWords(event.title+' '+(list?.model_name||'')));
    const later=saved&&[event.material.length&&event.day,list?.day].some(day=>day&&day>dayPlus(today,1));
    slot.innerHTML='<details class="departure-bag" data-bag="'+esc(key)+'" '+(open?'open':'')+'>'+
        '<summary>'+glyph('backpack')+'<span>'+esc(F('pack_my_bag'))+'</span>'+
        '<strong aria-live="polite">'+done+'/'+total+'</strong>'+glyph('arrow')+'</summary>'+
        '<div class="bag-items">'+(later?'<p class="muted">'+esc(F('bag_offline_days'))+'</p>':'')+items.map((item,i)=>{
            const heading=i===event.material.length&&list?
                '<h3>'+esc(list.model_name)+'</h3>'+(list.status==='conflict'?'<p class="error">'+esc(F('transfer_stale'))+'</p>':''):'';
            const picture=illustrated?packingIcon(item.line.name,swimming):'';
            return heading+'<label>'+picture+'<input type="checkbox" data-bag-index="'+i+'" '+
                (item.checked?'checked ':'')+(item.editable?'':'disabled')+'><span>'+esc(item.label)+'</span></label>';
        }).join('')+'</div></details>';
    const bag=slot.querySelector('details');
    const inputs=Array.from(bag.querySelectorAll('input'));
    const live=()=>me===owner&&bag.isConnected&&offlineMode===!!saved;
    inputs.forEach((input,i)=>input.onchange=async()=>{
        const item=items[i],checked=input.checked;
        if(!live()||!item.editable||bag.hasAttribute('aria-busy')){input.checked=item.checked;return;}
        const focus=input===document.activeElement;
        bag.setAttribute('aria-busy','true');
        inputs.forEach(control=>control.disabled=true);
        try{
            if(saved){
                if(item.structured)await OfflineWindow.packStructured(list,item.line,checked);
                else await OfflineWindow.pack(event,item.line,checked);
                if(live())offlineWindowView();
            }else{
                if(item.structured){
                    const updated=await fam('/event-checklists/'+list.id+'/check','PUT',{
                        material_id:item.line.material_id,revision:list.revision,checked});
                    if(!live())return;
                    list=updated;
                }else{
                    await planApi('/packing/'+event.id,'PUT',{day:event.day,item:item.line.name,checked});
                    if(!live())return;
                    item.line.checked=checked;
                }
                mountDepartureBag(slot,event,list,bag);
                OfflineWindow.refreshAfterEdit(owner);
            }
            if(focus&&me?.id===owner.id&&document.activeElement===document.body){
                const current=main.querySelector('.departure-bag[open]');
                if(current?.dataset.bag===key)current.querySelectorAll('input')[i]?.focus({preventScroll:true});
            }
        }catch(error){
            if(!live()||error.stale)return;
            input.checked=item.checked;
            if(error.status===409){toast(error.message);void render();return;}
            toast(saved?F('offline_storage_error'):error.message);
        }finally{
            if(live()){
                bag.removeAttribute('aria-busy');
                inputs.forEach((control,n)=>control.disabled=!items[n].editable);
            }
        }
    });
}
async function loadDepartureBag(slot,event,zone,previous){
    const owner=me;
    const live=()=>me===owner&&!offlineMode&&slot.isConnected;
    const day=OfflineWindow.civilDay(zone,new Date(event.start));
    const query=new URLSearchParams({child_id:owner.id,first:day,last:day,event_id:event.id});
    try{
        const rows=await fam('/event-checklists?'+query);
        if(!live())return;
        const list=rows.find(row=>!row.cancelled&&row.event_id===event.id&&row.day===event.day);
        mountDepartureBag(slot,event,list,previous);
    }catch(error){
        if(!live()||error.stale)return;
        // The agenda can still supply its own items if the additional list fails.
        mountDepartureBag(slot,event,null,previous);
        const retry=document.createElement('button');
        retry.className='secondary';retry.textContent=F('pack_my_bag')+' · '+F('Réessayer');
        retry.onclick=()=>{retry.disabled=true;void render();};
        slot.after(retry);
    }
}
async function childSummary(view,previousBag){
    const user=me;
    try{
        const result=await planApi('/agenda?include_departures=true&child_id='+user.id+'&first='+today+'&last='+dayPlus(today,extOptions.offline&&paired?Math.max(1,Math.min(7,Number(extOptions.offline_days)||1)):1));
        if(me!==user)return;
        const now=Date.now();
        const event=result.events.filter(item=>!item.departed&&Date.parse(item.departure)>now&&!['holiday','public_holiday'].includes(item.kind))
            .sort((a,b)=>Date.parse(a.departure)-Date.parse(b.departure))[0];
        if(view.day===view.today&&paired)void OfflineWindow.refresh(user);
        const box=document.createElement('section');
        box.className='card child-summary';
        const done=view.items.filter(item=>item.completed_at).length;
        box.innerHTML=`<div class="row"><img class="summary-avatar" src="/static/icons/${esc(extOptions.avatar||'person')}.svg" alt="">
            <div class="grow"><h2>${F('next_departure')}</h2>
            <p>${event?esc(freeTextLabel(event))+' · '+esc(planClock(event.departure)):F('no_events')}</p>
            ${event&&event.preparation!==event.departure?`<p class="muted">${F('prep_label')} · ${esc(planClock(event.preparation))}</p>`:''}</div>
            <a href="#extended">${F('family_tools')}</a></div>
            ${done===view.items.length&&done&&extOptions.encouragements?`<p class="done-text">${F('great_job')}</p>`:''}
            ${event?`<div class="departure-gear"></div><div class="actions"><button id="ready-prep">${F('ready')}</button>
            <button id="ready-go" class="secondary">${F('departed')}</button></div>`:''}`;
        if(event && event.day>today && user.display_profile && user.display_profile!=='default'){
            box.classList.add('later-departure');
            main.querySelector('.day-layout')?.append(box);
        }else if(event)main.querySelector('.day-overview')?.prepend(box);
        else main.querySelector('.day-tasks')?.append(box);
        if(event){
            void loadDepartureBag(box.querySelector('.departure-gear'),event,view.timezone,previousBag);
            for(const [id,anchor] of [['ready-prep','preparation'],['ready-go','departure']]){
                $('#'+id).onclick=async e=>{
                    try{
                        await rem('/ready/'+event.id,'PUT',{day:event.day,anchor,ready:true});
                        OfflineWindow.refreshAfterEdit(user);
                        if(me!==user||!box.isConnected)return;
                        e.target.disabled=true;
                        toast(F('saved'));
                        if(anchor==='departure')void render();
                    }catch(error){toast(error.message)}
                };
            }
        }
        sendNative(OfflineWindow.nativePayload(done,view.items.length,event?Date.parse(event.departure):0,user.language,view.timezone,view.day));
    }catch(error){
        // The signed 30-day window remains the sole new offline snapshot.
    }
}
window.addEventListener('online',()=>{if(offlineMode&&me?.role!=='parent')location.reload()});
