'use strict';
const mhApi=(path='',method='GET',body)=>api('/school/manual'+path,method,body);
const mhRange=p=>fmt(p.first)+' → '+fmt(p.last);
function mhChildren(selected){
    return '<div class="full"><p>'+esc(F('Enfants concernés'))+'</p>'+users.filter(u=>u.active&&u.role==='child').map(u=>check('mh-child-'+u.id,u.name,selected.includes(u.id))).join('')+'</div>';
}
const mhSelected=form=>users.filter(u=>u.active&&u.role==='child'&&on(form,'mh-child-'+u.id)).map(u=>u.id);
function mhPeriod(p={}){
    return extText('title',p.title||'','text','required maxlength="120"')+
        extText('first',p.first||today,'date','required')+extText('manual_last_inclusive',p.last||today,'date','required')+
        extSelect('kind',[['holiday',F('holiday')],['public_holiday',F('public_holiday')]],p.kind||'holiday')+
        extText('timezone',p.timezone||'Europe/Brussels','text','required maxlength="64"');
}
const mhRead=form=>({title:s(form,'title'),first:s(form,'first'),last:s(form,'manual_last_inclusive'),kind:s(form,'kind')});
function mhConfirmation(preview){
    const unique=preview.rows.filter(r=>r.status!=='duplicate');
    const overlap=unique.some(r=>r.status==='overlap');
    const names=uid=>users.find(u=>u.id===uid)?.name||String(uid);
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
        setTimeout(()=>mhConfirmation(preview),0);
    });
}
function manualHolidayFile(child,source='fwb_ics'){
    const published=source==='flanders_published'||source==='fwb_published';
    const fwb=source==='fwb_published';
    const fwbLabel='Fédération Wallonie-Bruxelles · 2026-08-01 → 2029-07-31';
    showForm(fwb?fwbLabel:F(source==='flanders_published'?'manual_flanders':'manual_ics'),
        mhChildren([child])+extText('timezone','Europe/Brussels','text','required')+
        (fwb?'<p class="full muted">'+esc(F('manual_preview_help'))+' · <a href="https://www.enseignement.be/calendrier-scolaire" target="_blank" rel="noopener noreferrer">'+esc(fwbLabel)+'</a></p>':
        source==='flanders_published'?'<p class="full muted">'+esc(F('manual_flanders_help'))+' · <a href="https://www.vlaanderen.be/onderwijs-en-vorming/wat-mag-en-moet-op-school/schoolvakanties-vrije-dagen-en-afwezigheden/schoolvakanties" target="_blank" rel="noopener noreferrer">Vlaanderen.be</a></p>':
        extSelect('manual_ics_type',[['fwb_ics','FWB — '+F('manual_ics')],['ics',F('manual_generic_ics')]],source)+'<div class="full"><label for="mh-file">'+esc(F('document_file'))+'</label><input id="mh-file" type="file" accept=".ics,text/calendar" required><p class="muted">'+esc(F('manual_ics_help'))+' · <a href="https://www.enseignement.be/calendrier-scolaire" target="_blank" rel="noopener noreferrer">Fédération Wallonie-Bruxelles</a></p></div>'),
        async form=>{
            const child_ids=mhSelected(form);
            if(!child_ids.length)throw Error(F('Sélectionne un enfant.'));
            let content='';
            if(!published){
                const file=$('#mh-file').files[0];
                if(!file||file.size>500000)throw Error(F('Invalid all-day school calendar file'));
                const bytes=new Uint8Array(await file.arrayBuffer());let binary='';
                for(let i=0;i<bytes.length;i+=16384)binary+=String.fromCharCode(...bytes.slice(i,i+16384));
                content=btoa(binary);
            }
            const preview=await mhApi('/file','POST',{child_ids,timezone:s(form,'timezone'),source:published?source:s(form,'manual_ics_type'),content});
            setTimeout(()=>mhConfirmation(preview),0);
        });
}
async function showManualHolidays(element,child){
    const rows=await mhApi('?child_id='+Number(child));
    const box=document.createElement('section');box.className='manual-holidays';box.id='manual-holidays';
    box.innerHTML='<h3>'+esc(F('manual_holidays'))+'</h3><p class="muted">'+esc(F('manual_holidays_help'))+'</p>'+
        '<div class="actions">'+extButton('mh-add','manual_add')+extButton('mh-file-add','manual_ics')+extButton('mh-flanders','manual_flanders')+'<button type="button" class="secondary" id="mh-fwb">Fédération Wallonie-Bruxelles · 2026–2029</button></div>'+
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
        if(!confirm(F('confirm_remove')+(row.linked?'\n'+F('manual_linked_warning'):'')))return;
        try{await mhApi('/'+row.id+'?revision='+encodeURIComponent(row.revision),'DELETE');await render()}catch(e){toast(e.message)}
    });
}
