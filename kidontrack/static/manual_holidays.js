'use strict';
const mhApi=(path='',method='GET',body)=>api('/school/manual'+path,method,body);
const mhRange=p=>fmt(p.first)+' → '+fmt(p.last);
function mhKids(){return users.filter(u=>u.active&&u.role==='child');}
function mhChildren(selected,kids=mhKids()){
    return '<div class="full"><p>'+esc(F('Enfants concernés'))+'</p>'+kids.map(u=>check('mh-child-'+u.id,u.name,selected.includes(u.id))).join('')+'</div>';
}
const mhSelected=form=>users.filter(u=>u.active&&u.role==='child'&&on(form,'mh-child-'+u.id)).map(u=>u.id);
function mhPeriod(p={}){
    return extText('title',p.title||'','text','required maxlength="120"')+
        planInput('start',p.first||today,'date','required')+extText('manual_last_inclusive',p.last||today,'date','required')+
        extSelect('kind',[['holiday',F('holiday')],['public_holiday',F('public_holiday')]],p.kind||'holiday')+
        extText('timezone',p.timezone||'Europe/Brussels','text','required maxlength="64"');
}
const mhRead=form=>({title:s(form,'title'),first:s(form,'start'),last:s(form,'manual_last_inclusive'),kind:s(form,'kind')});
function mhConfirmation(preview,kids=mhKids()){
    const unique=preview.rows.filter(r=>r.status!=='duplicate');
    const overlap=unique.some(r=>r.status==='overlap');
    const names=uid=>kids.find(u=>u.id===uid)?.name||String(uid);
    showForm(F('review_import'),
        '<div class="full"><p>'+esc(F('manual_preview_help'))+'</p>'+
        '<p>'+esc(F('manual_new'))+': '+unique.length+' · '+esc(F('manual_duplicates'))+': '+(preview.rows.length-unique.length)+'</p>'+
        '<div class="manual-preview-list">'+preview.rows.map(r=>'<p><strong>'+esc(names(r.child_id))+' · '+esc(r.period.title)+'</strong><br>'+esc(mhRange(r.period))+' · '+esc(F('manual_'+r.status))+(r.overlap?.length?'<br><small>'+esc(r.overlap.map(v=>v.title+' ('+mhRange(v)+')').join('; '))+'</small>':'')+'</p>').join('')+'</div>'+
        (overlap?check('allow_overlap',F('manual_allow_overlap'),false):'')+'</div>',
        async form=>{
            if(overlap&&!on(form,'allow_overlap'))throw Error(F('Confirm overlapping holidays explicitly'));
            const {child_ids,periods,timezone,source,revision}=preview;
            const r=await mhApi('/apply','POST',{child_ids,periods,timezone,source,revision,allow_overlap:overlap});
            toast(F('manual_new')+': '+r.inserted+' · '+F('manual_duplicates')+': '+r.skipped);
            return true;
        });
}
function manualHolidayAdd(child){
    showForm(F('manual_add'),mhChildren([child])+mhPeriod(),async form=>{
        const body={child_ids:mhSelected(form),periods:[mhRead(form)],timezone:s(form,'timezone')};
        if(!body.child_ids.length)throw Error(F('Sélectionne un enfant.'));
        const preview=await mhApi('/preview','POST',body);
        if(editor.isConnected&&modal.open)mhConfirmation(preview);
        return false;
    });
    const editor=$('#editor');
    editor.querySelector('[type=submit]').textContent=F('preview');
    editor.elements.start.onchange=()=>{
        const last=editor.elements.manual_last_inclusive;
        last.min=editor.elements.start.value;
        if(last.value<last.min)last.value=last.min;
    };
}
function manualHolidayFile(child,source='fwb_ics',kids=mhKids()){
    const published=source==='flanders_published'||source==='fwb_published';
    const fwb=source==='fwb_published';
    const fwbLabel='Fédération Wallonie-Bruxelles · 2026-08-01 → 2029-07-31';
    showForm(fwb?fwbLabel:F(source==='flanders_published'?'manual_flanders':'manual_ics'),
        mhChildren([child],kids)+(published?'':extText('timezone','Europe/Brussels','text','required'))+
        (fwb?'<p class="full muted">'+esc(F('manual_preview_help'))+' · <a href="https://www.enseignement.be/calendrier-scolaire" target="_blank" rel="noopener noreferrer">'+esc(fwbLabel)+'</a></p>':
        source==='flanders_published'?'<p class="full muted">'+esc(F('manual_flanders_help'))+' · <a href="https://www.vlaanderen.be/onderwijs-en-vorming/wat-mag-en-moet-op-school/schoolvakanties-vrije-dagen-en-afwezigheden/schoolvakanties" target="_blank" rel="noopener noreferrer">Vlaanderen.be</a></p>':
        extSelect('manual_ics_type',[['fwb_ics','FWB — '+F('manual_ics')],['ics',F('manual_generic_ics')]],source)+'<div class="full"><label for="mh-file">'+esc(F('document_file'))+'</label><input id="mh-file" type="file" accept=".ics,text/calendar" required><p class="muted">'+esc(F('manual_ics_help'))+' · <a href="https://www.enseignement.be/calendrier-scolaire" target="_blank" rel="noopener noreferrer">Fédération Wallonie-Bruxelles</a></p></div>'),
        async form=>{
            const child_ids=kids.filter(u=>on(form,'mh-child-'+u.id)).map(u=>u.id);
            if(!child_ids.length)throw Error(F('Sélectionne un enfant.'));
            let content='';
            if(!published){
                const file=$('#mh-file').files[0];
                if(!file||file.size>500000)throw Error(F('Invalid all-day school calendar file'));
                const bytes=new Uint8Array(await file.arrayBuffer());let binary='';
                for(let i=0;i<bytes.length;i+=16384)binary+=String.fromCharCode(...bytes.slice(i,i+16384));
                content=btoa(binary);
            }
            const preview=await mhApi('/file','POST',{child_ids,timezone:published?'Europe/Brussels':s(form,'timezone'),source:published?source:s(form,'manual_ics_type'),content});
            if(modal.open&&editor.isConnected)mhConfirmation(preview,kids);
            return false;
        });
    const editor=$('#editor');
    editor.querySelector('[type=submit]').textContent=F('preview');
}
async function showManualHolidays(element,child){
    const rows=await mhApi('?child_id='+Number(child));
    const box=document.createElement('section');box.className='manual-holidays';box.id='manual-holidays';
    box.innerHTML='<h3>'+esc(F('manual_holidays'))+'</h3><p class="muted">'+esc(F('manual_holidays_help'))+'</p>'+
        '<div class="actions">'+extButton('mh-add','manual_add')+extButton('mh-file-add','manual_ics')+'</div>'+
        '<div class="manual-preview-list">'+(rows.map(row=>'<article class="note"><strong>'+esc(row.title)+'</strong><p>'+esc(mhRange(row))+' · '+esc(row.source==='fwb_published'?'Fédération Wallonie-Bruxelles':F('manual_source_'+row.source))+'</p>'+
            (row.linked?'<p class="muted">'+esc(F('manual_linked_warning'))+'</p>':'')+
            (row.editable?'<div class="actions"><button class="secondary" data-mh-edit="'+row.id+'">'+esc(F('Modifier'))+'</button><button class="secondary" data-mh-delete="'+row.id+'">'+esc(F('Archiver'))+'</button></div>':'')+'</article>').join('')||'<p class="muted">'+esc(F('no_events'))+'</p>')+'</div>';
    element.append(box);
    $('#mh-add').onclick=()=>manualHolidayAdd(child);
    $('#mh-file-add').onclick=()=>manualHolidayFile(child);
    $('#mh-flanders').onclick=()=>manualHolidayFile(child,'flanders_published');
    $('#mh-fwb').onclick=()=>manualHolidayFile(child,'fwb_published');
    box.querySelectorAll('[data-mh-edit]').forEach(button=>button.onclick=()=>{
        const row=rows.find(r=>r.id===Number(button.dataset.mhEdit));
        showForm(F('manual_edit'),mhPeriod(row)+'<p class="full muted">'+esc(F('manual_linked_warning'))+'</p>'+check('allow_overlap',F('manual_allow_overlap'),false),form=>mhApi('/'+row.id,'PUT',{period:mhRead(form),timezone:s(form,'timezone'),revision:row.revision,allow_overlap:on(form,'allow_overlap')}));
    });
    box.querySelectorAll('[data-mh-delete]').forEach(button=>button.onclick=async()=>{
        const row=rows.find(r=>r.id===Number(button.dataset.mhDelete));
        if(!await confirmAction(button,F('confirm_remove')+(row.linked?'\n'+F('manual_linked_warning'):''),F('Supprimer'),true))return;
        try{await mhApi('/'+row.id+'?revision='+encodeURIComponent(row.revision),'DELETE');await render()}catch(e){toast(e.message)}
    });
}

// The two published calendars are part of the server. No provider lookup on open.
function schoolLocalChoices(context){
    const cards=[['fwb','Fédération Wallonie-Bruxelles','2026–2029'],['flanders','Vlaanderen','2026–2030']];
    return '<div class="school-local full"><strong>'+esc(F('school_included'))+'</strong>'+
        cards.map(([id,label,years])=>'<button type="button" class="secondary" data-requires-server '+
            (context==='setup'?'data-setup="'+id+'_published"':'id="mh-'+id+'"')+'><span>'+label+
            '</span> <small>'+years+'</small></button>').join('')+'</div>';
}
const schoolRegionName=code=>{
    try{return new Intl.DisplayNames([language],{type:'region'}).of(code)||code;}catch{return code;}
};
const schoolAuthority={fwb:['BE','BE-FR','Fédération Wallonie-Bruxelles'],
    flanders:['BE','BE-NL','Vlaanderen'],ostbelgien:['BE','BE-DE','Ostbelgien']};
function schoolProfileLabel(value){
    const official=schoolAuthority[value.source];
    const label=official?.[2]||(value.source==='france'?(value.group==='Corse'?'Corse':'Zone '+value.group):'OpenHolidays');
    return [schoolRegionName(value.country),label,F(value.kind)].join(' · ');
}
function schoolLocationFields(value={}){
    const country=value.country||'BE';
    // ISO 3166-1 identifiers are transport values only. Intl supplies local names offline.
    const regions='AD AE AF AG AI AL AM AO AQ AR AS AT AU AW AX AZ BA BB BD BE BF BG BH BI BJ BL BM BN BO BQ BR BS BT BV BW BY BZ CA CC CD CF CG CH CI CK CL CM CN CO CR CU CV CW CX CY CZ DE DJ DK DM DO DZ EC EE EG EH ER ES ET FI FJ FK FM FO FR GA GB GD GE GF GG GH GI GL GM GN GP GQ GR GS GT GU GW GY HK HM HN HR HT HU ID IE IL IM IN IO IQ IR IS IT JE JM JO JP KE KG KH KI KM KN KP KR KW KY KZ LA LB LC LI LK LR LS LT LU LV LY MA MC MD ME MF MG MH MK ML MM MN MO MP MQ MR MS MT MU MV MW MX MY MZ NA NC NE NF NG NI NL NO NP NR NU NZ OM PA PE PF PG PH PK PL PM PN PR PS PT PW PY QA RE RO RS RU RW SA SB SC SD SE SG SH SI SJ SK SL SM SN SO SR SS ST SV SX SY SZ TC TD TF TG TH TJ TK TL TM TN TO TR TT TV TW TZ UA UG UM US UY UZ VA VC VE VG VI VN VU WF WS YE YT ZA ZM ZW'.split(' ');
    const countries=[...new Set([country,...regions])].map(code=>[code,schoolRegionName(code)])
        .sort((a,b)=>a[1].localeCompare(b[1],language));
    const saved=key=>value[key]?[['','—'],[value[key],Object.values(schoolAuthority).find(row=>row[1]===value[key])?.[2]||F('setup_done')]]:[['','—']];
    return '<div class="full school-location">'+extSelect('country',countries,country)+
        '<button type="button" class="secondary" id="find-school-groups">'+esc(F('find_school_groups'))+'</button>'+
        '<span id="school-group-status" class="muted" role="status"></span>'+
        extSelect('group',saved('group'),value.group||'')+extSelect('subdivision',saved('subdivision'),value.subdivision||'')+
        extSelect('kind',[['holiday',F('holiday')],['public_holiday',F('public_holiday')]],value.kind||'holiday')+
        '<small>OpenHolidays API · ODbL</small></div>';
}
function schoolLocationNames(rows){
    const options=new Map();
    function add(records,depth){
        for(const row of records){
            if(!row||typeof row.code!=='string'||row.code.length>80||!Array.isArray(row.name))continue;
            const name=row.name.find(n=>n?.language===providerLanguage())?.text||row.name[0]?.text;
            if(name&&typeof name==='string')options.set(row.code,name);
            if(depth<3&&Array.isArray(row.children))add(row.children,depth+1);
        }
    }
    add(rows,0);
    return options;
}
function bindSchoolLocation(editor){
    const {country,group,subdivision,kind}=editor.elements;
    const find=editor.querySelector('#find-school-groups'),status=editor.querySelector('#school-group-status');
    let serial=0;
    function setVisible(){
        const belgian=country.value==='BE'&&kind.value==='holiday';
        group.required=belgian;
        group.parentElement.hidden=!belgian&&group.options.length===1;
        subdivision.parentElement.hidden=subdivision.options.length===1;
    }
    function fill(select,rows){
        const previous=select.value;
        const options=schoolLocationNames(rows);
        if(previous&&!options.has(previous))options.set(previous,select.selectedOptions[0].textContent);
        select.replaceChildren(new Option('—',''),...[...options].map(([key,label])=>new Option(label,key)));
        select.value=previous;
        return options.size;
    }
    country.onchange=()=>{
        serial++;find.disabled=false;status.textContent='';
        for(const select of [group,subdivision])select.replaceChildren(new Option('—',''));
        setVisible();
    };
    kind.onchange=setVisible;
    setVisible();
    find.onclick=async()=>{
        const ticket=++serial;
        find.disabled=true;status.textContent=F('calendar_loading');
        const query='?'+new URLSearchParams({country:country.value,language:providerLanguage()});
        const [groups,regions]=await Promise.allSettled(['groups','subdivisions'].map(part=>fam('/holiday-'+part+query)));
        if(ticket!==serial||!editor.isConnected)return;
        find.disabled=false;
        let count=0;
        if(groups.status==='fulfilled')count+=fill(group,groups.value);
        if(regions.status==='fulfilled')count+=fill(subdivision,regions.value);
        setVisible();
        status.textContent=count?F('school_groups_loaded'):groups.reason?.message||regions.reason?.message||F('school_groups_empty');
    };
}
function holidayImportDialog(child,first){
    showForm(F('import_holidays'),'<button type="button" class="full" id="school-quick">'+esc(F('school_online'))+'</button>'+schoolLocalChoices('agenda')+
        '<div class="full actions">'+extButton('mh-add','manual_add')+extButton('mh-file-add','manual_ics')+
        extButton('mh-online','public_holiday')+'</div>',()=>false);
    const editor=$('#editor');
    editor.querySelector('[type=submit]').parentElement.hidden=true;
    editor.querySelectorAll('button:not([type])').forEach(button=>button.type='button');
    editor.querySelector('#school-quick').onclick=()=>chooseSchool(child);
    editor.querySelector('#mh-add').onclick=()=>manualHolidayAdd(child);
    editor.querySelector('#mh-file-add').onclick=()=>manualHolidayFile(child);
    editor.querySelector('#mh-fwb').onclick=()=>manualHolidayFile(child,'fwb_published');
    editor.querySelector('#mh-flanders').onclick=()=>manualHolidayFile(child,'flanders_published');
    editor.querySelector('#mh-online').onclick=()=>{
        showForm(F('public_holiday'),schoolLocationFields({kind:'public_holiday'})+planInput('start',first,'date','required')+
            planInput('until',dayPlus(first,364),'date','required')+planInput('timezone','Europe/Brussels'),async form=>{
                const result=await planApi('/holidays/preview','POST',{child_id:child,country:s(form,'country'),group:s(form,'group'),
                    subdivision:s(form,'subdivision'),kind:s(form,'kind'),language:providerLanguage(),
                    first:s(form,'start'),last:s(form,'until'),timezone:s(form,'timezone')});
                if(modal.open&&active.isConnected)importReview(result);
                return false;
            });
        const active=$('#editor');
        bindSchoolLocation(active);
        active.querySelector('[type=submit]').textContent=F('preview');
    };
}

// A school chooses the calendar. No ISO code, source, year or account is needed.
function chooseSchool(child,kids=mhKids()){
    const kid=kids.find(k=>k.id===child);
    if(!kid)return;
    const owner=me, lang=providerLanguage(), epoch=apiSessionEpoch;
    const first=(Number(today.slice(0,4))-(today.slice(5)<'08-01'?1:0))+'-08-01';
    const blank=()=>new Option('—','');
    const regions=[['A','Besançon, Bordeaux, Clermont-Ferrand, Dijon, Grenoble, Limoges, Lyon, Poitiers'],
        ['B','Aix-Marseille, Amiens, Lille, Nancy-Metz, Nantes, Nice, Normandie, Orléans-Tours, Reims, Rennes, Strasbourg'],
        ['C','Créteil, Montpellier, Paris, Toulouse, Versailles'],['Corse','Corse']];
    let ready=null,serial=0;
    showForm(F('school_online'),
        '<p class="full guide-who">'+glyph('calendar')+esc(kid.name)+'</p>'+
        '<div class="full school-location">'+extSelect('country',[['','—'],['BE',schoolRegionName('BE')],['FR',schoolRegionName('FR')]],'')+
        extSelect('group',[],'')+extSelect('subdivision',[],'')+'</div>'+
        '<div class="full school-feed" aria-live="polite"></div>'+
        '<p class="muted small full">'+esc(F('school_auto'))+'</p>',async()=>{
            if(!live()||!ready)return false;
            lock(true);
            try{
                const body=ready, saved=await fam('/school-profile','PUT',body);
                if(!live())return false;
                const synced=await fam('/school-profile/'+saved.id+'/sync','POST');
                if(synced.error)throw Error(F(synced.error));
            }finally{if(live())lock(false);}
        });
    const editor=$('#editor'),{country,group,subdivision}=editor.elements;
    const feed=editor.querySelector('.school-feed'),submit=editor.querySelector('button[type=submit]');
    const live=()=>me===owner&&apiSessionEpoch===epoch&&editor.isConnected&&modal.open;
    const lock=busy=>{
        for(const field of [country,group,subdivision])field.disabled=busy;
    };
    country.required=true;
    submit.textContent=F('school_follow');
    function clear(){
        ready=null;submit.parentElement.hidden=true;feed.replaceChildren();
        editor.querySelector('#form-error').textContent='';
        return ++serial;
    }
    function options(field,pairs){
        field.replaceChildren(blank(),...pairs.map(([value,name])=>new Option(name,value)));
        field.parentElement.hidden=!pairs.length;
        field.required=!!pairs.length;
    }
    function fail(retry){
        feed.innerHTML='<p>'+esc(F('school_unavailable'))+'</p>';
        const button=document.createElement('button');
        button.type='button';button.className='secondary';button.textContent=F('Réessayer');button.onclick=retry;feed.append(button);
        if(['fwb','flanders'].includes(group.value)){
            const local=document.createElement('button');
            local.type='button';local.className='secondary';local.textContent=F('school_included');
            local.onclick=()=>manualHolidayFile(child,group.value+'_published',kids);
            feed.append(local);
        }
    }
    async function preview(){
        const ticket=clear(),code=country.value;
        if(!code||[group,subdivision].some(x=>x.required&&!x.value))return;
        const authority=code==='BE'?schoolAuthority[group.value]:null;
        const body={child_id:child,source:authority?group.value:code==='FR'?'france':'openholidays',
            country:code,group:authority?authority[1]:code==='FR'?group.value.split('|')[0]:group.value,
            subdivision:subdivision.value,kind:'holiday',language:lang,first,last:dayPlus(first,364),
            timezone:code==='FR'?'Europe/Paris':code==='BE'?'Europe/Brussels':SetupGuide.zone(),enabled:true,rolling:true};
        feed.textContent=F('calendar_loading');
        try{
            const dates=await fam('/school-profile/preview','POST',body);
            if(!live()||serial!==ticket)return;
            if(!dates.length)throw Error();
            const short=d=>new Intl.DateTimeFormat(language,{day:'numeric',month:'short',year:'numeric'}).format(new Date(d+'T12:00:00Z'));
            const next=dates.findIndex(d=>d.last>=today);
            feed.innerHTML='<div class="school-result"><strong>'+esc(F('holiday'))+' · '+dates.length+'</strong>'+
                '<small>'+esc(authority?authority[2]:code==='FR'?'Éducation nationale · '+(body.group==='Corse'?'Corse':'Zone '+body.group):'OpenHolidays · ODbL')+'</small>'+
                '<ol tabindex="0">'+dates.map((d,i)=>'<li'+(i===next?' class="upcoming"':'')+'><b>'+esc(d.title)+'</b><br>'+
                    esc(short(d.first)+(d.first===d.last?'':' → '+short(d.last)))+'</li>').join('')+'</ol></div>';
            const list=feed.querySelector('ol'),active=list.querySelector('.upcoming');
            if(active)list.scrollTop=active.offsetTop;
            ready=body;submit.parentElement.hidden=false;
        }catch{if(live()&&serial===ticket)fail(preview);}
    }
    async function locate(){
        const ticket=clear(),code=country.value;
        options(group,[]);options(subdivision,[]);
        group.labels[0].textContent=F('group');
        if(!code)return;
        if(code==='BE'){
            options(group,Object.entries(schoolAuthority).map(([id,a])=>[id,a[2]]));return;
        }
        if(code==='FR'){
            group.labels[0].textContent='Académie';
            options(group,regions.flatMap(([zone,cities])=>cities.split(', ').map(city=>[zone+'|'+city,city])).sort((a,b)=>a[1].localeCompare(b[1],'fr')));
            return;
        }
        feed.textContent=F('calendar_loading');
        try{
            const query='?'+new URLSearchParams({country:code,language:lang});
            const data=await Promise.all(['groups','subdivisions'].map(part=>fam('/holiday-'+part+query)));
            if(!live()||serial!==ticket)return;
            data.forEach((rows,i)=>{
                const choices=schoolLocationNames(rows);
                if(rows.length&&!choices.size)throw Error();
                options(i?subdivision:group,[...choices].sort((a,b)=>a[1].localeCompare(b[1],language)));
            });
            void preview();
        }catch{if(live()&&serial===ticket)fail(locate);}
    }
    country.onchange=locate;group.onchange=subdivision.onchange=preview;
    void locate();
    async function list(){
        if(!country.value)feed.textContent=F('calendar_loading');
        try{
            const codes=await fam('/holiday-countries?language='+lang);
            if(!live())return;
            if(!country.value)feed.replaceChildren();
            for(const [code,name] of codes.filter(c=>!['BE','FR'].includes(c)).map(c=>[c,schoolRegionName(c)]).sort((a,b)=>a[1].localeCompare(b[1],language))){
                country.add(new Option(name,code));
            }
        }catch{if(live()&&!country.value)fail(list);}
    }
    void list();
}
