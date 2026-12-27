'use strict';
const OfflineParent=(()=>{
    let childId='', day='';
    const LABELS={
        en:{pair:'Associate my parent device',password:'Confirm your password',trust:'Only associate a private device you control.',request:'Request synchronization of all devices',pending:'Synchronization requested',never:'Not yet synchronized',last:'Last synchronization',cached:'Saved planning — read-only data',unavailable:'This screen requires a server connection.',expiry:'Reconnect to renew access to your family data.',clear:'Clear local family data'},
        fr:{pair:'Associer mon appareil parent',password:'Confirmez votre mot de passe',trust:'Associez uniquement un appareil privé que vous contrôlez.',request:'Demander la synchronisation de tous les appareils',pending:'Synchronisation demandée',never:'Pas encore synchronisé',last:'Dernière synchronisation',cached:'Planning enregistré — données en lecture seule',unavailable:'Cet écran nécessite une connexion au serveur.',expiry:'Reconnectez-vous pour renouveler l’accès aux données familiales.',clear:'Effacer les données familiales locales'},
        nl:{pair:'Mijn ouderapparaat koppelen',password:'Bevestig je wachtwoord',trust:'Koppel alleen een privéapparaat dat je zelf beheert.',request:'Synchronisatie van alle apparaten aanvragen',pending:'Synchronisatie aangevraagd',never:'Nog niet gesynchroniseerd',last:'Laatste synchronisatie',cached:'Opgeslagen planning — alleen lezen',unavailable:'Voor dit scherm is een serververbinding nodig.',expiry:'Maak opnieuw verbinding om toegang tot gezinsgegevens te vernieuwen.',clear:'Lokale gezinsgegevens wissen'},
        de:{pair:'Mein Elterngerät verbinden',password:'Passwort bestätigen',trust:'Nur ein eigenes privates Gerät verbinden.',request:'Synchronisierung aller Geräte anfordern',pending:'Synchronisierung angefordert',never:'Noch nicht synchronisiert',last:'Letzte Synchronisierung',cached:'Gespeicherter Plan — schreibgeschützt',unavailable:'Dieser Bildschirm benötigt eine Serververbindung.',expiry:'Erneut verbinden, um den Zugriff auf Familiendaten zu erneuern.',clear:'Lokale Familiendaten löschen'}
    };
    const t=k=>(LABELS[language]||LABELS.en)[k];
    const get=()=>{const saved=OfflineWindow.get();return saved?.user.role==='parent'?saved:null};
    const valid=()=>{const saved=get();return saved&&OfflineWindow.fresh(saved.window)?saved:null};
    function cached(path){
        if(!offlineMode||me?.role!=='parent')return undefined;
        const saved=valid();
        if(!saved||saved.user.id!==me.id)return undefined;
        const w=saved.window;
        if(path==='/users')return structuredClone(w.users);
        if(path==='/routines')return structuredClone(w.routines);
        if(path==='/tasks')return structuredClone(w.definitions);
        return undefined;
    }
    function reset(){childId='';day='';}
    function controls(){
        return '<div class="actions"><button id="parent-reconnect">'+esc(F('reconnect'))+'</button><button id="parent-clear" class="danger">'+esc(t('clear'))+'</button></div>';
    }
    function bind(){
        const reconnect=$('#parent-reconnect'),clear=$('#parent-clear');
        if(reconnect)reconnect.onclick=()=>location.reload();
        if(clear)clear.onclick=()=>{if(confirmLocalClear()){resetSession();loginView()}};
    }
    async function view(){
        const saved=get();
        if(!saved)return false;
        offlineMode=true;
        if(!me||me.id!==saved.user.id||me.role!=='parent')me=saved.user;
        paired=!!saved.paired;
        AdminConnection.unavailable();
        if(!valid()){
            if(modal.open)modal.close();
            $('#header').hidden=true;
            main.innerHTML=hero('KidOnTrack',F('offline'),t('expiry'))+controls();
            bind();return true;
        }
        const w=saved.window;
        today=OfflineWindow.civilDay(w.timezone);
        nav();
        // Reuse the normal admin editors, but never let them send or persist changes offline.
        if(tab==='tasks'){await adminTasks();AdminConnection.apply();return true;}
        if(tab==='routines'){await adminRoutines();AdminConnection.apply();return true;}
        if(tab==='users'){await adminUsers();AdminConnection.apply();return true;}
        if(tab==='catalog'){libraryView();return true;}
        if(!['today','planner','history'].includes(tab)){
            main.innerHTML=hero('KidOnTrack',F('offline'),t('unavailable'))+controls();bind();return true;
        }
        const kids=w.users.filter(x=>x.role==='child'&&x.active);
        if(!kids.some(x=>String(x.id)===childId))childId='';
        if(!day||day<w.first||day>w.last)day=today;
        const items=w.tasks.filter(x=>x.day===day&&(!childId||x.members.some(m=>String(m.id)===childId)));
        const agenda=w.events.filter(x=>x.day===day&&(!childId||String(x.child_id)===childId));
        const rewards=w.rewards.filter(x=>!childId||String(x.child_id)===childId);
        const structured=(w.structured_checklists||[]).filter(row=>row.day===day&&(!childId||String(row.child_id)===childId));
        const name=id=>kids.find(x=>x.id===id)?.name||'';
        main.innerHTML=hero('KidOnTrack',F('offline'),t('cached')+' · '+fmt(w.last),controls())+
            '<section class="card"><label for="parent-off-child">'+esc(tr('Filtrer par enfant'))+'</label><select id="parent-off-child"><option value="">'+esc(tr('Tous les enfants'))+'</option>'+
            kids.map(x=>'<option value="'+x.id+'" '+(childId===String(x.id)?'selected':'')+'>'+esc(x.name)+'</option>').join('')+'</select>'+
            '<label for="parent-off-day">'+esc(F('offline_choose_day'))+'</label><input id="parent-off-day" type="date" min="'+esc(w.first)+'" max="'+esc(w.last)+'" value="'+esc(day)+'"></section>'+
            (w.manual_text_limited?'<p class="error">'+esc(F('task_text_offline_limit'))+'</p>':'')+
            '<section class="card"><h2>'+esc(tr('Tâches'))+'</h2>'+progress(items.filter(x=>x.completed_at).length,items.length)+
            items.map(x=>itemRow(x,true)).join('')+'</section>'+
            '<section class="card"><h2>'+esc(tr('Agenda'))+'</h2>'+agenda.map(e=>'<article class="task"><strong>'+esc(freeTextLabel(e))+'</strong><p>'+esc(name(e.child_id))+' · '+esc(planClock(e.start))+'–'+esc(planClock(e.end))+'</p>'+
                (e.material||[]).map(m=>'<p>'+esc(m.name)+'</p>').join('')+'</article>').join('')+'</section>'+
            (structured.length||w.structured_checklists_limited?'<section class="card"><h2>'+esc(F('structured_packing_models'))+'</h2>'+
                (w.structured_checklists_limited?'<p class="error">'+esc(F('structured_offline_limit'))+'</p>':'')+
                structured.map(row=>'<article class="note"><b>'+esc(name(row.child_id)+' · '+row.title)+'</b><p>'+esc(planClock(row.at)+' · '+row.model_name)+'</p>'+
                    (row.status==='conflict'?'<p class="error">'+esc(F('transfer_stale'))+'</p>':'')+
                    row.lines.map(line=>'<p>'+esc((line.checked?'✓ ':'')+line.quantity+' × '+line.name+(line.usage?' · '+F('material_usage_'+line.usage):''))+'</p>').join('')+'</article>').join('')+'</section>':'')+
            '<section class="card"><h2>'+esc(F('rewards'))+'</h2>'+rewards.map(g=>'<p>'+esc(name(g.child_id))+' · '+esc(g.title)+'</p>'+progress(g.progress,g.target)).join('')+'</section>';
        bind();
        $('#parent-off-child').onchange=e=>{childId=e.target.value;void view()};
        $('#parent-off-day').onchange=e=>{day=e.target.value;void view()};
        return true;
    }
    function augmentDevices(ds,config){
        if(me?.role!=='parent'||me.scoped)return;
        const section=document.createElement('section');
        section.className='card';
        section.innerHTML='<h2>'+esc(t('request'))+'</h2><button id="request-device-sync" data-requires-server>'+esc(t('request'))+'</button>'+
            ds.map(d=>'<p>'+esc(d.name)+' · '+esc(d.device_name)+' — '+esc(d.sync_pending?t('pending'):d.synced_at?t('last')+': '+new Date(d.synced_at).toLocaleString(language):t('never'))+'</p>').join('')+
            (config.pairing_enabled?'<h2>'+esc(t('pair'))+'</h2><p>'+esc(t('trust'))+'</p><button id="parent-pair" data-requires-server>'+esc(t('pair'))+'</button><div id="parent-pair-result"></div>':'');
        main.append(section);
        $('#request-device-sync').onclick=async()=>{try{await api('/offline/v1/request','POST');await render();void OfflineWindow.sync();}catch(e){toast(e.message)}};
        if($('#parent-pair'))$('#parent-pair').onclick=()=>{
            showForm(t('pair'),field('password',t('password'),input('password','','password','required maxlength="128" autocomplete="current-password"')),async f=>{
                const result=await api('/pairing/self','POST',{password:s(f,'password')});
                const holder=$('#parent-pair-result');
                if(holder){
                    holder.innerHTML='<p>'+esc(Installation.scan())+'</p><img width="420" height="420" style="max-width:100%;height:auto;background:white"  alt="QR code" src="'+esc(result.qr)+'"><p>'+esc(tr('invitation_single_use'))+'</p><input readonly aria-label="'+esc(tr('Lien d’invitation'))+'" value="'+esc(result.url)+'">';
                    // Keep the QR in the current screen; do not persist or mail it.
                    modal.close();
                }
                return false;
            });
        };
        AdminConnection.apply();
    }
    setInterval(()=>{if(offlineMode&&me?.role==='parent'&&get()&&!valid())void view()},10000);
    return {get,valid,cached,view,augmentDevices,reset};
})();
