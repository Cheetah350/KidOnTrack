'use strict';
const calApi=(path,method='GET',body)=>api('/calendar'+path,method,body);
async function showCalendarSync(el,childId){
    const data=await calApi('/connections');
    el.innerHTML='<h2>'+esc(F('calendar_sync'))+'</h2><p>'+esc(F('calendar_sync_privacy'))+'</p>'+
        '<div class="actions">'+['google','outlook'].map(p=>'<button type="button" data-cal-connect="'+p+'" '+(data.available[p]?'':'disabled')+'>'+esc(F('calendar_connect'))+' '+(p==='google'?'Google Calendar':'Outlook')+'</button>').join('')+'</div>'+
        (!Object.values(data.available).some(Boolean)?'<p class="muted">'+esc(F('calendar_not_configured'))+'</p>':'')+
        data.connections.map(c=>'<div class="note"><strong>'+esc(c.name)+'</strong> · '+esc(c.provider)+'<div class="actions"><button data-cal-sync="'+esc(c.id)+'">'+esc(F('calendar_review'))+'</button><button class="secondary" data-cal-disconnect="'+esc(c.id)+'">'+esc(F('calendar_disconnect'))+'</button></div></div>').join('');
    el.querySelectorAll('[data-cal-connect]').forEach(x=>x.onclick=()=>showForm(F('calendar_connect'),extText('name',x.dataset.calConnect==='google'?'Google Calendar':'Outlook','text','required maxlength="80"'),async form=>{
        const current=apiGuard(),editor=$('#editor'),native=window.__kotNativeVerifiedShell===true;
        const result=await calApi('/oauth/start','POST',{provider:x.dataset.calConnect,name:s(form,'name'),native});
        current();if(!modal.open||$('#editor')!==editor||!editor.isConnected)return false;
        if(!native){location.assign(result.url);return false;}
        // No OAuth state or provider code is persisted as an administrative draft.
        const url=new URL(result.url),state=result.state;
        if(!/^n_[A-Za-z0-9_-]{43}$/.test(state)||url.searchParams.get('state')!==state||
           !['https://accounts.google.com/o/oauth2/v2/auth','https://login.microsoftonline.com/common/oauth2/v2.0/authorize'].includes(url.origin+url.pathname))throw Error(F('oauth_failed'));
        showForm(F('calendar_connect'),'<p>'+esc(F('oauth_native_instructions'))+'</p><p><a href="'+esc(url.href)+'">'+esc(F('calendar_connect'))+'</a></p>',async()=>{
            current();await calApi('/oauth/complete-native','POST',{state});current();return true;
        });return false;
    }));
    el.querySelectorAll('[data-cal-disconnect]').forEach(x=>x.onclick=async()=>{
        if(!await confirmAction(x,F('calendar_disconnect_confirm'),F('calendar_disconnect'),true))return;
        try{await calApi('/connections/'+x.dataset.calDisconnect,'DELETE');await showCalendarSync(el,childId);}catch(e){toast(e.message)}
    });
    el.querySelectorAll('[data-cal-sync]').forEach(x=>x.onclick=async()=>{
        x.disabled=true;
        try{await calendarChooser(x.dataset.calSync,childId)}catch(e){toast(e.message)}finally{x.disabled=false}
    });
}
async function calendarChooser(id,childId){
    const path='/connections/'+id;
    const calendars=await calApi(path+'/calendars');
    if(!calendars.length)throw Error(F('calendar_no_calendars'));
    showForm(F('calendar_review'),extSelect('calendar_selection',calendars.map(c=>[c.id,c.name]),calendars[0].id)+
        extSelect('calendar_direction',[['push',F('calendar_push')],['pull',F('calendar_pull')]],'push')+
        '<div class="full" id="calendar-choice"><p class="muted">'+esc(F('calendar_loading'))+'</p></div>',async form=>{
            const choice={child_id:childId,direction:s(form,'calendar_direction'),calendar_id:s(form,'calendar_selection')};
            const event=s(form,'calendar_event');
            if(!event)throw Error(F('calendar_select_event'));
            if(choice.direction==='push')choice.local_id=Number(event);else choice.remote_id=event;
            const editor=$('#editor');
            const preview=await reviewPreview(editor,()=>calApi(path+'/preview','POST',choice));
            if(!preview)return false;
            const summary=v=>v?v.title+' · '+new Date(v.start).toLocaleString(language)+' – '+new Date(v.end).toLocaleString(language):'—';
            const message=F('calendar_confirm')+'\n\n'+F('calendar_local')+': '+summary(preview.local)+'\n'+F('calendar_remote')+': '+summary(preview.remote)+'\n\n'+F(choice.direction==='push'?'calendar_push':'calendar_pull')+(preview.conflict?'\n'+F('calendar_conflict'):'')+(preview.overwrite?'\n'+F('calendar_overwrite'):'');
            if(!await confirmAction(editor,message,F('sync_now')))return false;
            return commitReviewedForm(()=>calApi(path+'/apply','POST',{ticket:preview.ticket}));
        });
    let serial=0;
    async function populate(){
        const seq=++serial,target=$('#calendar-choice'),button=$('#editor button[type="submit"]');
        if(!target||!button)return;
        button.disabled=true;target.textContent=F('calendar_loading');
        try{
            const calendar=$('#f-calendar_selection').value,direction=$('#f-calendar_direction').value;
            const rows=direction==='push'?await calApi(path+'/local?child_id='+Number(childId)):await calApi(path+'/events?calendar_id='+encodeURIComponent(calendar));
            if(seq!==serial||!target.isConnected)return;
            const items=rows.filter(v=>!v.linked_calendar||v.linked_calendar===calendar);
            target.innerHTML=items.length?extSelect('calendar_event',items.map(v=>[v.id,v.title+' · '+new Date(v.start).toLocaleString(language)]),items[0].id):'<p>'+esc(F('calendar_no_events'))+'</p>';
            button.disabled=!items.length;
        }catch(e){if(seq===serial&&target.isConnected)target.textContent=e.message}
    }
    $('#f-calendar_selection').onchange=populate;$('#f-calendar_direction').onchange=populate;await populate();
}
