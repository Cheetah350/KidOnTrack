'use strict';
const $=s=>document.querySelector(s), main=$('#main'), modal=$('#modal');
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt=d=>new Intl.DateTimeFormat(language,{weekday:'long',day:'numeric',month:'long',year:'numeric'}).format(new Date(d+'T12:00:00'));
let apiSessionEpoch=0;
let me=null,today='', users=[], routines=[],tasks=[], tab='today', focus=false,filter='',historyDay='', busy=false,lastRender=0,pendingRender=false;
const LANGS={fr:'Français',nl:'Nederlands',en:'English',de:'Deutsch'};
const ACTIVE_LANGS=new Set(["fr","nl","en","de","ro","sk","sl","sv","et","fi","hr","hu","it","lv","lt","pl","pt","mt","bg","cs","da","el","es","bs","ca","lb","mk","uk","gl","no","ru","sq","sr","tr"]);
const DRAFT_LANGS=new Set();
const FALLBACK_LANGS=new Set();
const languageChoices=()=>Object.entries(LANGS).map(([k,n])=>[k,n+((FALLBACK_LANGS.has(k)||DRAFT_LANGS.has(k))?' (β · EN)':'')]);
const providerLanguage=()=>['fr','nl','en','de'].includes(language)?language.toUpperCase():'EN';
async function loadLanguages(){try{const r=await fetch('/static/locales/manifest.json');if(!r.ok)return;const m=await r.json();for(const x of m.languages||[]){if(!ACTIVE_LANGS.has(x.code)||typeof x.name!=='string'||!['baseline','machine-draft','reviewed'].includes(x.status))continue;LANGS[x.code]=x.name;if(x.status==='machine-draft')DRAFT_LANGS.add(x.code);if(x.fallback==='en')FALLBACK_LANGS.add(x.code)}}catch{}}
let language='fr', dict={}, routeNames,weekday,modeLabel,catalog={categories:{},tasks:[],courses:[]},paired=false;
const catalogItem=k=>catalog.tasks.find(x=>x.key===k);
const itemLabel=x=>x?.labels?.[language]||x?.labels?.en||x?.labels?.fr||Object.values(x?.labels||{})[0]||'';
const taskModel=o=>{if(o.catalog_snapshot){try{return JSON.parse(o.catalog_snapshot)}catch{}}return o.completed_at?null:catalogItem(o.catalog_key)};
// Historical catalog snapshots are immutable. Never render known corrupt
// machine-generated labels from a previous build; use the current safe catalog
// or English snapshot label, without rewriting the stored family history.
const unsafeCatalogLabel=v=>typeof v==='string'&&/brazzers|pornhub|xvideos|inexperienced|fuck|pornograph|გამოგზავნილია:|Հիմնական հոդված՝/i.test(v);
const taskText=o=>taskModel(o)?.manual_text?.[language]||{};
const freeTextLabel=(row,field='title')=>row?.text_variants&&Object.hasOwn(row.text_variants,language)?row.text_variants[language]:row?.[field]||'';
const taskDescription=o=>taskText(o).description||o.description||'';
const taskStep=(o,step)=>Object.hasOwn(taskText(o).steps||{},step)?taskText(o).steps[step]:step;
const taskTitle=o=>{
    const model=taskModel(o);
    if(taskText(o).title)return taskText(o).title;
    if(o.catalog_key?.startsWith('custom:'))return model?.labels?.[language]||o.title;
    const label=itemLabel(model);
    if(model&&unsafeCatalogLabel(label)){
        const current=itemLabel(catalogItem(o.catalog_key));
        return current&&!unsafeCatalogLabel(current)?current:model.labels?.en&&!unsafeCatalogLabel(model.labels.en)?model.labels.en:'KidOnTrack';
    }
    return label||o.title;
};
const iconArt=x=>x?.svg&&/^[a-z0-9-]+$/.test(x.svg)?`<img class="catalog-icon" src="/static/icons/${x.svg}.svg" alt="">`:esc(x?.icon||'✓');
// Larger illustrated equivalents for common early routines, including offline.
const pictures={
    bag:'<path d="M25 14V9a7 5 0 0 1 14 0v5" fill="none"/><rect x="7" y="29" width="50" height="28" rx="6" fill="#287c95"/><path d="M12 55V27a20 18 0 0 1 40 0v28q0 5-6 5H18q-6 0-6-5Z" fill="#f57b55"/><rect x="17" y="35" width="30" height="20" rx="5" fill="#ffcc58"/><path d="M18 42h28m-6 0v5"/><path d="m32 16 6 6-6 6-6-6Z" fill="white"/>',
    bottle:'<rect x="24" y="4" width="16" height="13" rx="3" fill="#ed7e56"/><path d="M24 15h16v6q6 4 6 10v23q0 6-6 6H24q-6 0-6-6V31q0-6 6-10Z" fill="#71cde0"/><path d="M18 32h28v18H18Z" fill="white"/><path d="M32 36q-9 10 0 10t0-10Z" fill="#3ba5c8" stroke="none"/>',
    homework:'<path d="M5 12q14-5 27 3 12-8 27-3v40q-15-5-27 3-13-8-27-3Z" fill="#ffbb55"/><path d="M9 8q12-4 23 3 13-7 23-3v38q-12-3-23 4-11-7-23-4Z" fill="#fffcf0"/><path d="M32 11v38m-17-31 10 2m-10 7 10 2m-10 7 10 2m13-18 10-2m-10 11 10-2m-10 11 10-2"/>',
    bed:'<path d="M7 54V13q0-5 6-5h38q6 0 6 5v41Z" fill="#db8752"/><rect x="13" y="15" width="38" height="19" rx="5" fill="#fff"/><path d="M6 57V28h52v29Z" fill="#77cbbb"/><path d="M6 38h52M13 57v4m38-4v4"/>',
    alarm:'<path d="M13 22Q0 15 11 6q9-6 14 7m14 0q5-13 14-7 11 9-2 16M19 48l-8 11m34-11 8 11" fill="#f58163"/><circle cx="32" cy="33" r="23" fill="#ffbd58"/><circle cx="32" cy="33" r="17" fill="#fff"/><path d="M32 21v12l8 5" fill="none"/>',
    set_table:'<circle cx="32" cy="32" r="20" fill="#97d7e4"/><circle cx="32" cy="32" r="14" fill="#fff"/><path d="M4 13v13h5V13M6 26v28m52 0V12q-6 6-4 22h4" fill="#ffbd58"/>'
};
function taskIcon(o){
    const x=taskModel(o)||catalog.tasks.find(t=>Object.values(t.labels).some(v=>v.toLowerCase()===o.title.toLowerCase()));
    const color=x?.color||catalog.categories[x?.category]?.color||'#3e8b80';
    const key=x?.key||o.catalog_key;
    const picture=['5-7','8-11'].includes(document.body.dataset.profile)&&Object.prototype.hasOwnProperty.call(pictures,key);
    const art=picture?`<svg viewBox="0 0 64 64" fill="none" stroke="#1b4051" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round">${pictures[key]}</svg>`:iconArt(x);
    return `<span class="task-icon" style="--tile:${esc(color)}" aria-hidden="true">${art}</span>`;
}
async function loadCatalog(){try{const r=await fetch('/static/catalog.json?v=090rc1offline15');if(r.ok)catalog=await r.json()}catch{}}
const tr=k=>Object.hasOwn(dict,k)?dict[k]:String(k);
function localizedCount(key,count){
    const locale=['en','fr','nl','de'].includes(language)?language:'en';
    const form=new Intl.PluralRules(locale).select(count)==='one'?'one':'other';
    const value=dict[key+'_'+form];
    return typeof value==='string'&&value.includes('{count}')?value.replace('{count}',new Intl.NumberFormat(locale).format(count)):new Intl.NumberFormat(locale).format(count);
}
// Explicit system identity, not a string-based translation of family data.
const ROUTINE_LABELS={
    en:{type:'Routine type',custom:'Custom name'},
    fr:{type:'Type de routine',custom:'Nom personnalisé'},
    nl:{type:'Type routine',custom:'Eigen naam'},
    de:{type:'Routinentyp',custom:'Eigener Name'}
};
const routineKeys=['morning','after_school','evening'];
const routineLabels=()=>({
    ...(ROUTINE_LABELS[language]||ROUTINE_LABELS.en),
    morning:tr('routine_morning'),after_school:tr('routine_after_school'),evening:tr('routine_evening')
});
const routineKey=r=>{
    const key=r?.routine_system_key??r?.system_key;
    return routineKeys.includes(key)?key:null;
};
const routineLabel=r=>{
    const key=routineKey(r);
    return key?routineLabels()[key]:(r?.routine_name??r?.name??'');
};
// A task shown outside its routine group needs its own context, even without a due time.
function taskPeriod(item,label=routineLabel(item)){
    if(!label)return '';
    const key=routineKey(item)||'routines';
    return '<span class="task-period" data-routine="'+key+'">'+glyph(key)+'<bdi>'+esc(label)+'</bdi></span>';
}
function langSelect(value,id='language'){return `<select id="${id}" aria-label="${tr('Langue')}">${languageChoices().map(([k,n])=>`<option value="${esc(k)}" ${k===value?'selected':''}>${esc(n)}</option>`).join('')}</select>`;}
let localeLoad=0, englishCatalog=null;
const LOCALE_RECOVERY_NOTICE={
    en:{message:'The interface language could not be loaded. Reconnect and try again. Your saved data stays on this device.',retry:'Try again'},
    fr:{message:'Impossible de charger la langue de l’interface. Reconnecte-toi et réessaie. Tes données enregistrées restent sur cet appareil.',retry:'Réessayer'},
    nl:{message:'De taal van de interface kon niet worden geladen. Maak opnieuw verbinding en probeer het nog eens. Je opgeslagen gegevens blijven op dit apparaat.',retry:'Opnieuw proberen'},
    de:{message:'Die Sprache der Oberfläche konnte nicht geladen werden. Stelle die Verbindung wieder her und versuche es erneut. Deine gespeicherten Daten bleiben auf diesem Gerät.',retry:'Erneut versuchen'}
};
function localeRecoveryView(preferred){
    const code=Object.hasOwn(LOCALE_RECOVERY_NOTICE,preferred)?preferred:'en';
    const notice=LOCALE_RECOVERY_NOTICE[code];
    document.documentElement.lang=code;
    $('#header').hidden=true;
    main.innerHTML='<section class="card"><h1>KidOnTrack</h1><p role="status">'+esc(notice.message)+'</p><button id="locale-retry">'+esc(notice.retry)+'</button></section>';
    $('#locale-retry').onclick=()=>location.reload();
}
async function fetchLocale(code){
    try{
        const response=await fetch('/static/locales/'+code+'.json');
        if(!response.ok)return null;
        const value=await response.json();
        if(!value||typeof value!=='object'||Array.isArray(value))return null;
        const pairs=Object.entries(value).filter(([k,v])=>k&&typeof v==='string'&&v.trim());
        return pairs.length?Object.fromEntries(pairs):null;
    }catch{return null;}
}
async function loadLanguage(lang){
    const preferred=ACTIVE_LANGS.has(lang)?lang:'en', epoch=++localeLoad;
    // A failed selected-language request must not discard an already loaded
    // English reference. The manifest is useful for names, not authorization.
    const [reference,selected]=await Promise.all([fetchLocale('en'),preferred==='en'?Promise.resolve(null):fetchLocale(preferred)]);
    if(epoch!==localeLoad)return false;
    if(reference)englishCatalog=reference;
    if(!englishCatalog&&!selected)return false;
    language=selected?preferred:'en';
    dict={...(englishCatalog||{}),...(selected||{})};
    if(selected&&!Object.hasOwn(LANGS,preferred)){
        let name=preferred;
        try{name=new Intl.DisplayNames([preferred],{type:'language'}).of(preferred)||preferred}catch{}
        LANGS[preferred]=name;DRAFT_LANGS.add(preferred);
    }
    try{localStorage.setItem('kidontrack-language',preferred)}catch{}
    document.documentElement.lang=language;
routeNames={today:tr("Aujourd’hui"),tasks:tr("Tâches"),routines:tr("Routines"),users:tr("Comptes"),history:tr("Historique"),settings:tr("Paramètres")};
weekday=Array.from({length:7},(_,i)=>new Intl.DateTimeFormat(language,{weekday:"short",timeZone:"UTC"}).format(new Date(Date.UTC(2026,0,5+i))));
modeLabel={individual:tr("Individuelle"),shared:tr("Partagée"),rotation:tr("Alternance")};
routeNames.planner=tr('Agenda');routeNames.extended=tr('family_tools');routeNames.catalog=tr('Catalogue');routeNames.devices=tr('Appareils');$('#logout').textContent=tr('Déconnexion');$('#theme').title=tr('Changer le thème');$('#theme').setAttribute('aria-label',tr('Changer le thème'));$('footer').textContent='KidOnTrack · v0.9RC1 · '+tr('Planifie. Prépare. N’oublie rien.');return true;}
function browserName(){const ua=navigator.userAgent;return /iPad|iPhone/.test(ua)?'iOS / iPadOS':/Android/.test(ua)?'Android':/Windows/.test(ua)?'Windows':/Macintosh/.test(ua)?'macOS':'Linux / Browser';}
function theme(){let saved;try{saved=localStorage.getItem('myroutine-theme')}catch{}document.documentElement.dataset.theme=saved|| (matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light');}
theme(); $('#theme').onclick=()=>{try{localStorage.setItem('myroutine-theme',document.documentElement.dataset.theme==='dark'?'light':'dark')}catch{}theme()};
let toastTimer;
function visibleMessage(node,message){
    node.textContent=message;
    node.scrollIntoView({block:'nearest'});
}
function toast(message){
    // A fixed page notification sits behind the native top layer of a dialog.
    const notice=$('#action-confirm [role=status]:not(#action-server-status)')||(modal.open&&$('#form-notice'));
    if(notice){visibleMessage(notice,message);return;}
    const t=$('#toast');
    t.textContent=message;t.classList.add('show');
    clearTimeout(toastTimer);toastTimer=setTimeout(()=>t.classList.remove('show'),4000);
}

// A WebView may silently reject browser prompts. Keep the editor underneath
// intact and accept only an explicit click for the same view and account.
function confirmAction(source,message,action,danger=false){
    if(!source?.isConnected||$('#action-confirm')||modal.open!==modal.contains(source))return Promise.resolve(false);
    const session=apiGuard(),route=location.hash,offline=offlineMode;
    const valid=()=>{
        try{session();}catch{return false;}
        return source.isConnected&&!source.closest('[hidden]')&&modal.open===modal.contains(source)
            &&location.hash===route&&offlineMode===offline;
    };
    if(!valid())return Promise.resolve(false);
    const dialog=document.createElement('dialog');
    dialog.id='action-confirm';
    dialog.setAttribute('role','alertdialog');
    dialog.setAttribute('aria-labelledby','action-title');
    dialog.setAttribute('aria-describedby','action-message');
    dialog.innerHTML='<h2 id="action-title"></h2><div id="action-message" dir="auto" tabindex="0"></div>'+
        '<p role="status"></p><div class="actions"><button type="button" class="secondary" autofocus id="action-cancel"></button>'+
        '<button type="button" id="action-accept"></button></div>';
    const cancel=dialog.querySelector('#action-cancel'),accept=dialog.querySelector('#action-accept');
    dialog.querySelector('#action-title').textContent=action;
    dialog.querySelector('#action-message').textContent=message;
    cancel.textContent=tr('Annuler');
    accept.textContent=action;
    if(danger)accept.className='danger';
    if(me?.role==='parent'&&!offline){
        accept.dataset.requiresServer='1';
        const status=document.createElement('p');
        status.id='action-server-status';status.className='note';status.hidden=true;
        status.setAttribute('role','status');
        dialog.querySelector('.actions').before(status);
    }
    $('#toast').classList.remove('show');
    document.body.append(dialog);
    AdminConnection.apply();
    return new Promise(resolve=>{
        const observer=new MutationObserver(()=>{if(!valid()||!dialog.isConnected)finish(false);});
        let settled=false;
        function finish(ok){
            if(settled)return;
            settled=true;
            const accepted=ok&&!accept.disabled&&dialog.open&&dialog.isConnected&&valid();
            observer.disconnect();
            window.removeEventListener('hashchange',dismiss);
            window.removeEventListener('pagehide',dismiss);
            window.removeEventListener('storage',checkSession);
            if(dialog.open)dialog.close();
            dialog.remove();
            resolve(accepted);
        }
        const dismiss=()=>finish(false);
        const checkSession=()=>{if(!valid())dismiss();};
        cancel.onclick=dismiss;
        accept.onclick=()=>finish(true);
        dialog.oncancel=e=>{e.preventDefault();dismiss();};
        dialog.onclose=dismiss;
        window.addEventListener('hashchange',dismiss);
        window.addEventListener('pagehide',dismiss);
        window.addEventListener('storage',checkSession);
        observer.observe(document.body,{childList:true,subtree:true,attributes:true,attributeFilter:['open','hidden']});
        try{dialog.showModal();cancel.focus({preventScroll:true});}
        catch{dismiss();toast(tr('Erreur'));}
    });
}

// Signed clients deliberately block secondary web windows. Keep the licence
// local and expose school source URLs for copying without leaving an editor.
document.addEventListener('click',async event=>{
    const link=event.target.closest('a[target="_blank"]');
    if(!link||!window.__kotNativeVerifiedShell)return;
    event.preventDefault();
    if(link.pathname==='/static/icons/LICENSE.txt'&&link.origin===location.origin){
        const open=link.parentElement.querySelector('pre');
        if(open){open.remove();return;}
        try{
            const response=await fetch('/static/icons/LICENSE.txt');
            if(!response.ok)throw Error();
            const text=await response.text();
            if(!link.isConnected||link.parentElement.querySelector('pre'))return;
            const block=document.createElement('pre');
            block.className='local-license';block.tabIndex=0;
            block.textContent=text;link.after(block);block.focus();
        }catch{if(link.isConnected)toast(tr('Erreur'));}
    }else if(link.protocol==='https:'){
        const url=link.parentElement.querySelector('input[readonly]')||document.createElement('input');
        url.readOnly=true;url.value=link.href;
        url.setAttribute('aria-label',link.textContent);
        link.after(url);url.focus();url.select();
    }
});
function apiGeneration(){try{return localStorage.getItem('kot-offline-generation');}catch{return null;}}
let logoutInProgress=false;
function apiGuard(allowLogout=false){const owner=me,epoch=apiSessionEpoch,generation=apiGeneration();return ()=>{if((logoutInProgress&&!allowLogout)||me!==owner||apiSessionEpoch!==epoch||apiGeneration()!==generation){const e=Error(tr('Session expirée'));e.stale=true;throw e;}};}
async function api(path,method='GET',body){
    const current=apiGuard();current();
    if(OfflineWindow.isLocked()&&!['/me','/login','/pairing/redeem','/logout'].includes(path))throw Error(tr('Session expirée'));
    if(method==='GET'){const cached=OfflineParent.cached(path);if(cached!==undefined)return cached;}
    if(me?.role==='parent'&&!['GET','HEAD','OPTIONS'].includes(method.toUpperCase())){
        try{await AdminConnection.requireOnline();}catch(e){current();throw e;}
    }
    current();
    let r;
    try{r=await fetch('/api'+path,{method,headers:{'X-KidOnTrack':'1',...(body!==undefined?{'Content-Type':'application/json'}:{})},...(body!==undefined?{body:JSON.stringify(body)}:{})});}
    catch{current();AdminConnection.unavailable();const e=Error(tr("Connexion au serveur indisponible. Réessaie lorsque le réseau revient."));e.network=true;throw e;}
    current();
    if(!r.ok){
        // Revoke local display rights immediately; an error body can stall.
        if(r.status===401&&path!=='/login'&&path!=='/pairing/redeem'){
            await sessionExpired();const error=Error(tr('Session expirée'));error.status=401;throw error;
        }
        const v=await r.json().catch(()=>({}));current();
        if([502,503,504].includes(r.status)&&!(r.status===502&&typeof v.detail==='string'&&
            /^\/family\/(holiday-(groups|countries|subdivisions)|school-profile\/preview)/.test(path)))AdminConnection.unavailable();
        const error=Error(typeof v.detail==='string'?tr(v.detail):Array.isArray(v.detail)?tr('Vérifie les champs du formulaire.') : tr('Erreur')+' '+r.status);error.status=r.status;if(['GET','HEAD'].includes(method.toUpperCase())&&[502,503,504].includes(r.status))error.network=true;throw error;
    }
    let value;try{value=await r.json();}catch(e){current();throw e;}current();return value;
}
async function explicitLogout(){
    if(!me||authenticating)return;
    authenticating=true;
    try{
        const before=apiGuard();
        if(me.role==='parent')await AdminConnection.requireOnline();
        before();
        // Reserve the transition before the HTTP request. A 401 from an
        // earlier sync must not lock the departing account after logout.
        // Old replies and new ordinary API calls are both barred.
        logoutInProgress=true;apiSessionEpoch++;
        const current=apiGuard(true);
        AdminConnection.unavailable();
        try{
            const response=await fetch('/api/logout',{method:'POST',headers:{'X-KidOnTrack':'1'},cache:'no-store',redirect:'error'});
            current();
            if(!response.ok||response.redirected)throw Error(tr('Session expirée'));
            const result=await response.json();current();
            if(result?.ok!==true)throw Error(tr('Session expirée'));
            resetSession();loginView();
        }catch(e){
            // Delivery may have succeeded even if the response was lost.
            // Never clear pending data or claim logout in that case. Lock
            // this same generation and require recovery; do not touch a
            // newer account, generation or document.
            current();
            await sessionExpired();
            throw e;
        }finally{logoutInProgress=false;}
    }finally{authenticating=false;}
}
async function nativeBackup(current){
    const headers={'X-KidOnTrack':'1'},options={headers,cache:'no-store',redirect:'error'};
    const bad=()=>Error(tr('Sauvegarde impossible'));
    let ticket;
    try{
        const start=await fetch('/api/backup/native/start',{...options,method:'POST'});current();
        if(start.status===401){await sessionExpired();throw bad();}
        if(!start.ok||start.redirected)throw bad();
        const meta=await start.json();current();
        if(typeof meta?.ticket!=='string'||!/^[A-Za-z0-9_-]{43}$/.test(meta.ticket))throw bad();
        ticket=meta.ticket;
        if(meta.chunk_size!==1048576||!Number.isSafeInteger(meta.size)||meta.size<1||meta.size>64*1048576)throw bad();
        const parts=[];
        for(let offset=0;offset<meta.size;offset+=meta.chunk_size){
            current();
            const r=await fetch('/api/backup/native/'+ticket+'/'+offset,options);current();
            if(r.status===401){await sessionExpired();throw bad();}
            if(!r.ok||r.redirected||r.headers.get('Content-Type')?.split(';')[0].trim().toLowerCase()!=='application/octet-stream')throw bad();
            const bytes=await r.arrayBuffer();current();
            if(bytes.byteLength!==Math.min(meta.chunk_size,meta.size-offset))throw bad();
            parts.push(bytes);
        }
        current();return new Blob(parts,{type:'application/octet-stream'});
    }finally{
        if(ticket){
            current();
            try{await fetch('/api/backup/native/'+ticket,{...options,method:'DELETE'});}catch{/* server expires the anonymous file */}
            current();
        }
    }
}
async function downloadBackup(){
    const current=apiGuard();
    if(me?.role!=='parent'||me.scoped)throw Error(tr('Sauvegarde impossible'));
    try{
        await AdminConnection.requireOnline();current();
        if(globalThis.__kotIOSNativeTransport===true||globalThis.__kotAndroidBackup===true||globalThis.__kotAndroidNativeTransport===true||globalThis.__kotWindowsBackup===true){
            const result=await KotNativeTransport.exportBackup(me.id);current();
            if(result==='unauthorized'){await sessionExpired();throw Error(tr('Session expirée'));}
            if(result==='cancelled')return;
            if(result!=='saved')throw Error(tr('Sauvegarde impossible'));
            toast(tr('Sauvegarde téléchargée'));return;
        }
        const r=await fetch('/api/backup',{method:'POST',headers:{'X-KidOnTrack':'1'},cache:'no-store',redirect:'error'});current();
        if(r.status===401){await sessionExpired();throw Error(tr('Session expirée'));}
        if(!r.ok||r.redirected||r.headers.get('Content-Type')?.split(';')[0].trim().toLowerCase()!=='application/octet-stream')throw Error(tr('Sauvegarde impossible'));
        const blob=await r.blob();current();
        const url=URL.createObjectURL(blob);
        try{const link=document.createElement('a');link.href=url;link.download=`KidOnTrack-${today}.sqlite3`;link.click();}
        finally{setTimeout(()=>URL.revokeObjectURL(url),2000);}
        toast(tr('Sauvegarde téléchargée'));
    }catch(e){current();throw e;}
}
let authenticating=false;
async function authenticate(path,body){
    if(authenticating)throw Error(tr('Session expirée'));
    authenticating=true;
    const current=apiGuard();
    try{
        const locked=OfflineWindow.isLocked(),owner=locked?await OfflineWindow.recoveryOwner():null;
        current();
        const v=await api(path,'POST',{...body,...(owner?{recovery_user_id:owner.id}:{})});
        current();
        if(!locked){resetSession();return v;}
        // A server-side session may have been committed just before a
        // renderer interruption. Always verify its actual online identity.
        const verified=await api('/me');current();
        if(v.user?.id!==verified.user?.id||v.user?.role!==verified.user?.role||!!v.user?.scoped!==!!verified.user?.scoped)
            throw Error(tr('Session expirée'));
        await OfflineWindow.recover(verified.user,verified.paired===true,current);
        resetSession(true);return verified;
    }finally{authenticating=false;}
}
async function sessionExpired(){
    const locked=OfflineWindow.lockSession();
    resetSession(true);loginView();
    try{await locked;}catch{toast(F('offline_storage_error'));}
}
function recoveryPrompt(){
    if(!OfflineWindow.isLocked())return '';
    const label=OFFLINE_WINDOW_NOTICE[language]||OFFLINE_WINDOW_NOTICE.en;
    return '<div id="recovery-notice"><p class="muted">'+esc(label.recoveryRequired)+'</p><button class="secondary" id="recovery-clear">'+esc(F('clear_local'))+'</button></div>';
}
function bindRecoveryClear(){
    const clear=$('#recovery-clear');if(!clear)return;
    const notice=$('#recovery-notice'),generation=apiGeneration();
    void OfflineWindow.recoveryOwner().then(owner=>{
        if(!owner&&notice?.isConnected&&apiGeneration()===generation)notice.hidden=true;
    }).catch(()=>{});
    clear.onclick=async()=>{
        const label=OFFLINE_WINDOW_NOTICE[language]||OFFLINE_WINDOW_NOTICE.en;
        if(authenticating||!await confirmAction(clear,label.clearPending,F('clear_local'),true)||authenticating)return;
        authenticating=true;clear.disabled=true;
        const current=apiGuard();
        try{
            try{await fetch('/api/logout',{method:'POST',headers:{'X-KidOnTrack':'1'},cache:'no-store',redirect:'error'});}catch{}
            current();resetSession();loginView();
        }catch(e){if(!e.stale)toast(e.message);}
        finally{authenticating=false;clear.disabled=false;}
    };
}
function loginView(){useProfile('default');document.body.classList.remove('child-mode');if(modal.open)modal.close();$('#header').hidden=true;main.innerHTML=`<section class="card login"><div class="brand"><img class="brand-logo" src="/static/icon-192.png" alt=""> KidOnTrack</div><div class="eyebrow">${tr("Ton espace personnel")}</div><h1>${tr("Connexion")}</h1><p class="muted">${tr("Retrouve tes tâches et organise ta journée.")}</p>${langSelect(language)}<form id="login"><div class="field"><label for="username">${tr("Identifiant")}</label><input id="username" name="username" autocomplete="username" required maxlength="40"></div><div class="field"><label for="password">${tr("Mot de passe")}</label><input id="password" name="password" type="password" autocomplete="current-password" required maxlength="128"></div><p class="error" id="login-error"></p><button>${tr("Se connecter")}</button></form><button class="secondary pair-open" id="pair-open">${tr('Associer un appareil')}</button>${recoveryPrompt()}</section>`;bindRecoveryClear();if(typeof Installation!=='undefined')void Installation.entry(location.hash==='#setup');$('#language').onchange=async e=>{await loadLanguage(e.target.value);loginView()};$('#pair-open').onclick=()=>pairView();$('#login').onsubmit=async e=>{e.preventDefault();const b=e.target.querySelector('button');b.disabled=true;try{const v=await authenticate('/login',{...Object.fromEntries(new FormData(e.target)),device_name:browserName()});me=v.user;AdminConnection.confirm(me);paired=!!v.paired;await loadLanguage(me.language);await loadOptions();await applyCatalogOverrides();today=v.today;filter='';historyDay=today;tab='today';location.hash='today';await render();}catch(e){if($('#login-error'))$('#login-error').textContent=e.message;}finally{b.disabled=false;}};}
function resetSession(preserve=false){
    apiSessionEpoch++;
    if(typeof SetupGuide!=='undefined')SetupGuide.reset();
    KotNativeTransport.cancelBackup();
    if(!preserve)clearOffline();else offlineMode=false;
    OfflineParent.reset();
    sendNative({type:'clear'});
    me=null;AdminConnection.reset();paired=false;users=[];tasks=[];routines=[];filter='';focus=false;
    extChild=null;extSection='tomorrow';planChild=null;planFirst='';planLast='';planView=7;
    applyOptions({animations:true});
}
$('#logout').onclick=async()=>{try{await explicitLogout();}catch(e){if(!e.stale)toast(e.message)}};
// Locally drawn outline icons. Text labels remain the accessible names.
const lineArt={
    today:'M3 10 12 3l9 7v10H15v-7H9v7H3Z',
    planner:'M5 5h14q2 0 2 2v12q0 2-2 2H5q-2 0-2-2V7q0-2 2-2ZM7 3v4m10-4v4M3 10h18M8 14h2m4 0h2m-8 3h2',
    tasks:'M9 5H5q-2 0-2 2v12q0 2 2 2h14q2 0 2-2V7q0-2-2-2h-4M9 3h6v4H9Zm-1 11 3 3 5-6',
    routines:'M5 9a7.5 7.5 0 0 1 13-2l2 2m0-5v5h-5m4 6a7.5 7.5 0 0 1-13 2l-2-2m0 5v-5h5',
    users:'M12 8a4 4 0 1 0-8 0 4 4 0 1 0 8 0ZM2 20v-1a6 5 0 0 1 12 0v1M16 5a3 3 0 1 1 0 6m1 3q5 0 5 6',
    extended:'M4 3h6v7H3V4ZM14 3h6l1 1v6h-7ZM3 14h7v7H4l-1-1ZM14 14h7v6l-1 1h-6Z',
    history:'M3 5v5h5m-5 0a9 9 0 1 1 2 8m7-11v5l3 2',
    catalog:'M12 6Q8 3 2 5v14q6-2 10 1 4-3 10-1V5q-6-2-10 1Zm0 0v14',
    devices:'M12 17H3V4h16v3M6 20h5m-3 0v-3m6-7h7v11h-7Zm3 8h1',
    settings:'M3 6h3m5 0h10M6 4h5v4H6ZM3 17h10m5 0h3m-8-2h5v4h-5Z',
    backpack:'M9 5V4a2 2 0 0 1 2-2h2a2 2 0 0 1 2 2v1M4 20v-9a6 6 0 0 1 6-6h4a6 6 0 0 1 6 6v9a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2ZM8 22v-7a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v7M8 16h8M11 9h2',
    morning:'M2 17h20M6 20h12M6 17a6 6 0 1 1 12 0M12 4v3M4 8l2 2m14-2-2 2',
    after_school:'M12 5a7 7 0 1 0 0 14 7 7 0 1 0 0-14M12 1v1m0 20v1M1 12h1m20 0h1M4 4l1 1m14 14 1 1M4 20l1-1M19 5l1-1',
    evening:'M20 15A9 9 0 1 1 9 3a9 9 0 0 0 11 12Zm-3-12v6m-3-3h6',
    more:'M5 12h.2M12 12h.2M19 12h.2',
    close:'M6 6l12 12M6 18 18 6',
    arrow:'M4 12h16m-7-7 7 7-7 7'
};
function glyph(key){
    return `<svg class="glyph" viewBox="0 0 24 24" fill="none" stroke="currentColor"
        stroke-width="${key==='more'?4:1.8}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <path d="${Object.prototype.hasOwnProperty.call(lineArt,key)?lineArt[key]:lineArt.routines}"/></svg>`;
}
const profiles=['default','5-7','8-11','12-15','16-18'];
const profileName=value=>tr(value==='default'?'display_default':'display_'+value.replace('-','_'));
function useProfile(value){
    const profile=profiles.includes(value)?value:'default';
    document.body.dataset.profile=profile;
    return profile;
}
function profileField(user){
    return `<div id="profile-option" class="field full">
        <label for="f-display_profile">${esc(tr('display_profile'))}</label>
        ${select('display_profile',profiles.map(key=>[key,profileName(key)]),user.display_profile||'default')}
        <p class="small muted" id="profile-help">${esc(tr('display_help'))}</p></div>`;
}
function showMenu(open){
    const trigger=$('#nav-more');
    trigger.setAttribute('aria-expanded',String(open));
    trigger.innerHTML=glyph(open?'close':'more')+esc(tr(open?'nav_less':'nav_more'));
    $('#header').classList.toggle('menu-open',open);
}
$('#nav-more').onclick=()=>showMenu(!$('#header').classList.contains('menu-open'));
$('#header').addEventListener('keydown',e=>{
    if(e.key==='Escape'&&$('#header').classList.contains('menu-open')){
        showMenu(false);
        $('#nav-more').focus();
    }
});
$('#nav').addEventListener('click',()=>showMenu(false));
function setupEntry(welcome){
    const heading=welcome?`<h2>${esc(tr('family_welcome'))}</h2>`:'';
    const shortcut=welcome?button(tr("+ Nouveau compte"),'edit-user','','secondary'):'';
    return `<section class="setup-start card ${welcome?'welcome':''}"><div>
        ${heading}<p>${esc(tr('family_intro'))}</p></div>
        <div class="actions"><button type="button" data-setup-open data-requires-server>${esc(tr('family_start'))} ${glyph('arrow')}</button>
        ${shortcut}</div></section>`;
}
function dayMeter(done,total){
    const percentage=total?100*done/total:0;
    return `<div class="day-meter" aria-hidden="true">
        <svg viewBox="0 0 84 84" fill="none" stroke-width="8"><circle cx="42" cy="42" r="36"/>
        <circle cx="42" cy="42" r="36" pathLength="100" stroke-dasharray="${percentage} 100"
            transform="rotate(-90 42 42)" stroke-linecap="round"/></svg>
        <strong>${Math.round(percentage)}%</strong></div>`;
}
function childStages(items,next,clock){
    const open=items.filter(o=>!o.completed_at),done=items.filter(o=>o.completed_at);
    const stage=(title,rows,kind)=>!rows.length?'':`<section class="card routine-block ${kind}">
        <div class="row between"><h2>${esc(tr(title))}</h2><span class="tag">${rows.length}</span></div>
        ${rows.map(o=>itemRow(o,false,o===next,clock,true)).join('')}</section>`;
    return stage('Prochaine tâche',open.slice(0,1),'stage-current')+
        stage('daily_upcoming',open.slice(1),'stage-next')+
        stage('daily_finished',done,'stage-done');
}

// Preserve enough scroll room when translations, zoom or safe areas enlarge the dock.
if(typeof ResizeObserver==='function'){
    const dock=$('#nav');
    new ResizeObserver(()=>{
        const mobile=getComputedStyle(dock).position==='fixed';
        const height=mobile&&!$('#header').classList.contains('menu-open')?dock.offsetHeight:0;
        if(height)document.documentElement.style.setProperty('--dock-height',height+'px');
    }).observe(dock);
}
function nav(){
    $('#logout').hidden=me.role==='child'&&paired;
    document.body.classList.toggle('child-mode',me.role==='child');
    useProfile(me.role==='child'?me.display_profile:'default');
    $('#nav-more').hidden=me.role!=='parent'||!!me.scoped;
    const tabs=me.scoped?['extended']:me.role==='parent'?['today','planner','tasks','users','routines','extended','catalog','history','devices','settings']:['today','planner','extended','history','settings','devices'];
    if(!tabs.includes(tab))tab=me.scoped?'extended':'today';
    $('#header').hidden=false;
    const navBar=$('#nav'), signature=JSON.stringify(tabs.map(t=>[t,routeNames[t]]));
    // Keep links and their keyboard focus during the periodic dashboard refresh.
    if(navBar.dataset.signature!==signature){
        showMenu(false);
        navBar.innerHTML=tabs.map(t=>`<a href="#${t}">${glyph(t)}<span>${esc(routeNames[t])}</span></a>`).join('');
        navBar.dataset.signature=signature;
    }
    const changed=navBar.dataset.route!==tab;
    let active=null;
    for(const a of navBar.querySelectorAll('a')){
        const selected=a.hash==='#'+tab;
        a.classList.toggle('active',selected);
        if(selected){a.setAttribute('aria-current','page');active=a}
        else a.removeAttribute('aria-current');
    }
    if(changed&&active){
        // Reveal the selected tab without moving the document vertically or
        // stealing keyboard focus (the child grid needs no horizontal scroll).
        const box=navBar.getBoundingClientRect(), link=active.getBoundingClientRect();
        if(link.top<box.top)navBar.scrollTop-=box.top-link.top;
        else if(link.bottom>box.bottom)navBar.scrollTop+=link.bottom-box.bottom;
        if(link.left<box.left)navBar.scrollLeft-=box.left-link.left+4;
        else if(link.right>box.right)navBar.scrollLeft+=link.right-box.right+4;
    }
    navBar.dataset.route=tab;
}
function hero(k,t,d,a=''){return `<section class="hero"><div><div class="eyebrow">${esc(k)}</div><h1>${esc(t)}</h1><p class="muted">${esc(d)}</p></div><div class="actions">${a}</div></section>`;}
function button(text,action,id='',cls=''){return `<button type="button" class="${cls}" data-action="${action}" data-id="${id}">${esc(text)}</button>`;}
function avatar(u){return `<span class="avatar" style="background:${esc(u.color)}">${esc(u.name[0]?.toUpperCase())}</span>`;}
function progress(n,t,label=true){return `${label?`<div class="row between"><span class="small muted">${tr("Progression")}</span><strong>${n}/${t}</strong></div>`:''}<div class="progress" role="progressbar" aria-label="${esc(tr("Progression"))}" aria-valuenow="${n}" aria-valuemin="0" aria-valuemax="${Math.max(t,1)}"><span style="width:${t?100*n/t:0}%"></span></div>`;}
function userFilter(){return `<select id="filter" class="filter" aria-label="${tr("Filtrer par enfant")}"><option value="">${tr("Tous les enfants")}</option>${users.filter(u=>u.role==='child').map(u=>`<option value="${u.id}" ${String(u.id)===filter?'selected':''}>${esc(u.name)}</option>`).join('')}</select>`;}
function nowLocal(timeZone='Europe/Brussels'){return new Intl.DateTimeFormat('en-GB',{timeZone,hour:'2-digit',minute:'2-digit',hourCycle:'h23'}).format(new Date());}
function itemRow(o,hist=false,next=false,clock=nowLocal(),showPeriod=false){
    const period=showPeriod?routineLabel(o):'';
    const done=!!o.completed_at,late=!done&&o.due_time&&(hist||o.due_time<clock);
    const disabled=hist||(me.role==='child'&&done&&o.completed_by!==me.id);
    return `<div class="task row ${next?'next-task':''} ${done?'checked':''}">${hist?`<span class="check" aria-hidden="true">${done?'✓':'–'}</span>`:`<button class="check" data-action="toggle" data-id="${o.id}" data-done="${done?'0':'1'}" aria-label="${done?tr("Annuler"):tr("Terminer")} : ${esc(taskTitle(o))}${period?' · '+esc(period):''}" aria-pressed="${done}" ${disabled?'disabled':''}>${done?'✓':me.display_profile==='5-7'&&(next||focus)?esc(tr("Terminer")):''}</button>`}${taskIcon(o)}<div class="grow">${taskPeriod(o,period)}${next&&!showPeriod?'<div class="eyebrow">'+esc(tr('Prochaine tâche'))+'</div>':''}<h3>${esc(taskTitle(o))}</h3>${taskDescription(o)?`<p class="muted">${esc(taskDescription(o))}</p>`:''}${me.role==='parent'?`<p class="muted">${o.members.map(x=>esc(x.name)).join(' · ')} ${o.mode==='shared'?tr("· Partagée"):''}</p>`:''}${done&&o.completed_by_name?`<p class="done-text">${tr("Validée par")} ${esc(o.completed_by_name)}</p>`:''}</div>${o.due_time?`<span class="tag ${late?'late':''}">${esc(o.due_time)}</span>`:''}</div>`;}
function familyOverview(items){
    const cards=users.filter(u=>u.role==='child'&&u.active).map(u=>{
        const mine=items.filter(o=>o.members.some(m=>m.id===u.id));
        const count=mine.filter(o=>o.completed_at).length;
        return `<button class="family-member secondary" data-action="select-child" data-id="${u.id}"
            aria-label="${esc(tr("Voir ses tâches"))} · ${esc(u.name)} · ${count}/${mine.length}">
            ${avatar(u)}<span class="member-name">${esc(u.name)}</span><strong>${count}/${mine.length}</strong>
            <span class="member-meter"><span style="width:${mine.length?100*count/mine.length:0}%"></span></span>
            <span aria-hidden="true" class="member-arrow">›</span></button>`;
    });
    return cards.length?`<div class="family-members">${cards.join('')}</div>`:'';
}

function dayRoutines(items,hist,child,timeZone){
    if(!items.length)return `<div class="card empty">${hist?tr("Aucune tâche enregistrée à cette date."):tr("Aucune tâche prévue aujourd’hui.")}</div>`;
    const next=child&&items.find(o=>!o.completed_at);
    if(child&&focus)return next
        ? `<section class="card focus"><h2 class="eyebrow">${tr("Prochaine tâche")}</h2>${itemRow(next,false,false,nowLocal(timeZone),true)}</section>`
        : `<div class="card empty done-text">${tr("Tout est terminé pour aujourd’hui.")}</div>`;
    if(child&&['5-7','8-11'].includes(me.display_profile))return childStages(items,next,nowLocal(timeZone));
    const groups=new Map();
    for(const o of items){
        const key=JSON.stringify([o.routine_system_key||null,o.routine_name]);
        if(!groups.has(key))groups.set(key,[]);
        groups.get(key).push(o);
    }
    const clock=nowLocal(timeZone);
    return Array.from(groups.values(),rows=>{
        const first=rows[0];
        return `<section class="card routine-block">
            <div class="row between"><h2><span class="routine-symbol" data-routine="${esc(first.routine_system_key)}">${glyph(first.routine_system_key)}</span>${esc(routineLabel(first))}</h2>
            <span class="tag">${first.start_time?esc(first.start_time)+' · ':''}${rows.filter(x=>x.completed_at).length}/${rows.length}</span></div>
            ${rows.map(o=>itemRow(o,hist,o===next,clock)).join('')}</section>`;
    }).join('');
}

async function dashboard(hist=false){
    const parent=me.role==='parent',child=!hist&&!parent;
    if(parent)users=await api('/users');
    const qs=new URLSearchParams();
    if(hist)qs.set('day',historyDay||today);
    if(filter&&parent)qs.set('user_id',filter);
    const v=await api('/occurrences?'+qs);
    today=v.today;
    if(parent)SetupGuide.setZone(v.timezone);
    if(child)me.display_profile=useProfile(v.display_profile??me.display_profile);
    const items=v.items,n=items.filter(x=>x.completed_at).length;
    if(!hist&&parent&&!items.length&&!users.some(u=>u.role==='child'&&u.active)){
        main.innerHTML=hero(tr("Mon organisation"),tr("Tableau de bord"),fmt(v.day))+setupEntry(true);
        return;
    }
    const action=hist
        ? `<input type="date" class="filter" id="history-day" value="${esc(v.day)}" max="${today}" aria-label="${tr("Date de l’historique")}">`
        : child?button(tr("Ajouter une tâche"),'personal','','secondary')
        : users.some(u=>u.role==='child'&&u.active)?button(tr("+ Nouvelle tâche"),'quick-task')
        : button(tr("+ Nouveau compte"),'edit-user');
    const heading=hist?tr("Historique"):parent?tr("Tableau de bord"):`${tr("Bonjour")} ${me.name}`;
    const intro=hero(hist?tr("Journal"):tr("Mon organisation"),heading,fmt(v.day),(parent?userFilter():'')+action);
    const overview=`<div class="card day-progress">
        <div class="row between">${dayMeter(n,items.length)}<div class="goal-label"><div class="eyebrow">${hist?tr("Bilan"):tr("Objectif du jour")}</div>
        <div class="big">${n} / ${items.length}</div><span class="muted small">${tr("tâches terminées")}</span></div>
        ${child?button(focus?tr("Toutes les tâches"):tr("Mode focus"),'focus','','secondary'):''}</div>
        ${progress(n,items.length,false)}
        ${!hist&&parent&&!filter?familyOverview(items):''}</div>`;
    // Preserve the keyboard position when a periodic refresh replaces the list.
    const active=document.activeElement;
    const restore=main.contains(active)&&active.matches('#filter,#history-day,[data-action=focus],[data-action=quick-task],[data-action=personal],[data-action=toggle],[data-action=select-child]');
    const previousBag=main.querySelector('.departure-bag[open]');
    main.innerHTML=intro+`<div class="day-layout"><div class="day-overview">${overview}</div>
        <div class="day-tasks">${dayRoutines(items,hist,child,v.timezone)}</div></div>`;
    if(restore){
        const replacement=active.id?document.getElementById(active.id):
            Array.from(main.querySelectorAll('[data-action]')).find(el=>
                el.dataset.action===active.dataset.action&&el.dataset.id===active.dataset.id);
        (replacement||main.querySelector('#filter,[data-action=focus]'))?.focus({preventScroll:true});
    }
    if(child){
        showOnlineSyncNotice();
        const target=document.createElement('div');
        target.id='child-weather';
        main.querySelector('.hero .actions').prepend(target);
        await attachSteps(v);
        await childSummary(v,previousBag);
        loadChildWeather(target,me.id,v.day);
    }
    if($('#filter'))$('#filter').onchange=e=>{filter=e.target.value;render()};
    if($('#history-day'))$('#history-day').onchange=e=>{historyDay=e.target.value;render()};
}

async function quickTask(trigger){
    if(me?.role!=='parent'||offlineMode||tab!=='today')return;
    if(trigger.hasAttribute('aria-busy'))return;
    trigger.setAttribute('aria-busy','true');
    try{
        const data=await Promise.all([api('/users'),api('/routines'),api('/tasks')]);
        if(!trigger.isConnected||modal.open||tab!=='today')return;
        [users,routines,tasks]=data;
        editTask(null);
        const selected=users.find(u=>u.role==='child'&&u.active&&String(u.id)===filter);
        if(selected)$('#editor').elements['user'+selected.id].checked=true;
    }finally{trigger.removeAttribute('aria-busy')}
}
async function adminTasks(){[users,routines,tasks]=await Promise.all([api('/users'),api('/routines'),api('/tasks')]);main.innerHTML=hero(tr("Administration"),tr("Tâches"),tr("Configure les obligations et leur attribution."),button(tr("+ Nouvelle tâche"),'edit-task'))+`<div class="card table-wrap"><table><thead><tr><th>${tr("Tâche")}</th><th>${tr("Attribution")}</th><th>${tr("Récurrence")}</th><th>${tr("Actions")}</th></tr></thead><tbody>${tasks.map(t=>`<tr><td><strong>${taskIcon(t)} ${esc(taskTitle(t))}</strong><span class="sub">${esc(routineLabel(routines.find(r=>r.id===t.routine_id)))} ${t.due_time?'· '+esc(t.due_time):''} ${!t.active?tr("· Archivée"):''}</span></td><td>${t.user_ids.map(id=>esc(users.find(u=>u.id===id)?.name)).join(', ')}<span class="sub">${modeLabel[t.mode]}</span></td><td>${t.recurrence==='daily'?tr("Chaque jour"):t.recurrence==='once'?esc(t.start_date):t.days.map(d=>weekday[d]).join(', ')}<span class="sub">${t.personal_owner?tr("Personnelle"):''}</span></td><td><div class="actions">${button(tr("Modifier"),'edit-task',t.id,'secondary')}${t.active?button(tr("Archiver"),'archive-task',t.id,'danger'):''}</div></td></tr>`).join('')}</tbody></table>${tasks.length?'':`<p class="empty">${tr("Ajoute ta première tâche.")}</p>`}</div>`;}
async function adminRoutines(){routines=await api('/routines');main.innerHTML=hero(tr("Administration"),tr("Routines"),tr("Crée des périodes adaptées à la journée."),button(tr("+ Nouvelle routine"),'edit-routine'))+`<div class="grid">${routines.map(r=>`<div class="card"><h2>${esc(routineLabel(r))}</h2><p class="muted">${esc(r.start_time||tr("Sans heure"))} ${r.active?'':tr("· Archivée")}</p><div class="actions">${button(tr("Modifier"),'edit-routine',r.id,'secondary')}${r.active?button(tr("Archiver"),'archive-routine',r.id,'danger'):''}</div></div>`).join('')}</div>`;}
async function adminUsers(){users=await api('/users');main.innerHTML=hero(tr("Administration"),tr("Comptes familiaux"),tr("Chaque membre dispose de son propre espace."),button(tr("+ Nouveau compte"),'edit-user'))+`<div class="grid">${users.map(u=>`<div class="card"><div class="row">${avatar(u)}<div class="grow"><h2 style="margin:0">${esc(u.name)}</h2><span class="muted small">${esc(u.username)} · ${u.role==='parent'?tr("Parent"):tr("Enfant")}</span></div></div><p class="muted small">${u.active?tr("Compte actif"):tr("Compte désactivé")}${u.role==='child'&&profiles.includes(u.display_profile)?' · '+esc(profileName(u.display_profile)):''}</p>${button(tr("Modifier"),'edit-user',u.id,'secondary')}</div>`).join('')}</div>`;}
async function settings(){main.innerHTML=hero(tr("Mon espace"),tr("Paramètres"),me.name)+(me.role==='parent'&&!me.scoped?setupEntry(false)+'<section class="card" id="maintenance"></section>':'')+`<div class="card"><h2>${tr('Langue')}</h2>${langSelect(language)}</div>`+`<div class="card"><h2>${tr("Apparence")}</h2><p class="muted">${tr("Choisis le thème de cet appareil.")}</p>${button(tr("Changer le thème"),'theme','','secondary')}</div>${me.role==='parent'?`<div class="card" id="weather-settings"></div><div class="card"><h2>${tr("Sauvegarde")}</h2><p class="muted">${tr("Télécharge une copie de la base de données. Elle contient des données privées et les empreintes des mots de passe. Conserve-la dans un emplacement protégé.")}</p>${button(tr("Télécharger la sauvegarde"),'backup')}</div>`:''}<div class="card"><h2>${tr("Installation")}</h2><p>${tr("Dans un navigateur compatible, utilise le menu « Installer l’application » ou « Ajouter à l’écran d’accueil ». HTTPS est requis. La synchronisation des tâches nécessite une connexion au serveur.")}</p><p class="muted small"><a href="/static/icons/LICENSE.txt" target="_blank" rel="noopener">Font Awesome Free 6.7.2 — CC BY 4.0</a></p><p class="muted small">${tr("KidOnTrack v0.9.0-dev · Sans publicité ni service cloud obligatoire.").replace("v0.9.0-dev","v0.9RC1")}</p></div>`;$('#language').onchange=async e=>{try{await api('/preferences','PUT',{language:e.target.value});me.language=e.target.value;await loadLanguage(me.language);render()}catch(e){toast(e.message)}};if($('#maintenance'))await Installation.maintenance();if($('#weather-settings'))await weatherSettings($('#weather-settings'));}
async function render(){if(!me)return;const owner=me,epoch=apiSessionEpoch;if(offlineMode&&me.role==='parent'){await OfflineParent.view();return;}if(offlineMode&&me.role==='child'){offlineView();return;}if(busy){pendingRender=true;return;}busy=true;try{nav();if(tab==='extended')await extendedView();else if(tab==='today'||tab==='history')await dashboard(tab==='history');else if(tab==='tasks')await adminTasks();else if(tab==='routines')await adminRoutines();else if(tab==='users')await adminUsers();else if(tab==='devices')await deviceView();else if(tab==='planner')await plannerView();else if(tab==='catalog')libraryView();else await settings();if(me===owner&&apiSessionEpoch===epoch&&!offlineMode&&me.role==='parent'&&!me.scoped){if(typeof SetupGuide!=='undefined')SetupGuide.mount();AdminConnection.apply()}lastRender=Date.now();if(me?.role==='parent'&&!me.scoped)void OfflineWindow.sync();}catch(e){if(e.stale||me!==owner||apiSessionEpoch!==epoch)return;if(e.network&&me?.role==='parent'){AdminConnection.unavailable();if(!modal.open&&OfflineParent.valid())await OfflineParent.view();return}if(e.network&&(OfflineWindow.get()||snapshot())){offlineView();return}if(me)main.innerHTML=`<div class="card"><p class="error">${esc(e.message)}</p>${button(tr("Réessayer"),'refresh')}</div>`;}finally{busy=false;if(pendingRender){pendingRender=false;render();}}}
function libraryView(){main.innerHTML=hero(tr('Administration'),tr('Catalogue'),tr('Modèles de tâches et matières scolaires'))+Object.entries(catalog.categories).map(([k,c])=>`<section class="card catalog-section" style="--tile:${c.color}"><h2>${iconArt(c)} ${esc(itemLabel(c))}</h2><div class="catalog-grid">${(k==='courses'?catalog.courses:catalog.tasks.filter(x=>x.category===k)).map(x=>`<div class="catalog-tile"><span aria-hidden="true">${iconArt(x)}</span><strong>${esc(itemLabel(x))}</strong></div>`).join('')}</div></section>`).join('');}
function field(name,label,html,full=false){return `<div class="field ${full?'full':''}"><label for="f-${name}">${esc(label)}</label>${html}</div>`;}
function input(name,value='',type='text',extra=''){return `<input id="f-${name}" name="${name}" type="${type}" value="${esc(value)}" ${extra}>`;}
function select(name,options,value){return `<select id="f-${name}" name="${name}">${options.map(([v,l])=>`<option value="${esc(v)}" ${String(v)===String(value)?'selected':''}>${esc(l)}</option>`).join('')}</select>`;}
function check(name,label,checked){return `<label><input type="checkbox" name="${name}" ${checked?'checked':''}> ${esc(label)}</label>`;}
function labelFields(labels={}){
    const row=code=>field(code,LANGS[code],input(code,labels[code]||'','text','maxlength="100"'));
    return row(language)+'<details class="full"><summary>'+esc(tr('Langue'))+'</summary>'+
        Object.keys(LANGS).filter(k=>k!==language).map(row).join('')+'</details>';
}
function timeZoneChoices(editor){
    // Keep the submitted IANA value, even when the device has an older zone list.
    for(const node of editor.querySelectorAll('input[name="timezone"],input[name="tt_timezone"],input[name$="-timezone"]')){
        if(node.type!=='text'||!Intl.supportedValuesOf)continue;
        const zones=[...new Set([node.value,'UTC',...Intl.supportedValuesOf('timeZone')])];
        const control=document.createElement('select');
        control.id=node.id;control.name=node.name;control.required=node.required;
        for(const zone of zones)control.add(new Option(zone.replaceAll('_',' ').replaceAll('/',' · '),zone));
        control.value=node.value;
        if(node.labels[0])node.labels[0].textContent=tr('tt_timezone');
        node.replaceWith(control);
    }
}
function formGuidance(editor){
    if(editor.querySelector('.repeat-more'))bindRepeat(editor);
    const add=editor.querySelector('#more-minutes');
    if(add){
        const list=editor.querySelector('.reminders');
        add.hidden=list.children.length>=10;
        add.onclick=()=>{
            const entry=list.lastElementChild.cloneNode(true),minute=entry.querySelector('input');
            minute.value='';list.append(entry);minute.focus();add.hidden=list.children.length>=10;
        };
    }
    timeZoneChoices(editor);
    for(const field of editor.querySelectorAll('.field')){
        const label=field.querySelector(':scope > label[for]');
        const nested=field.querySelector('label input[type=checkbox]');
        if(nested&&label&&label.textContent.trim()===nested.parentElement.textContent.trim())label.remove();
    }
    const position=editor.querySelector('input[name=position]')?.closest('.field');
    if(position){
        const more=document.createElement('details');
        more.innerHTML='<summary>'+esc(tr('Paramètres'))+'</summary>';
        position.replaceWith(more);more.append(position);
    }
    editor.addEventListener('invalid',e=>{
        for(let parent=e.target.parentElement;parent!==editor;parent=parent.parentElement){
            if(parent.tagName==='DETAILS')parent.open=true;
        }
    },true);
}
function suggestLogin(){
    const name=$('#f-name'),login=$('#f-username');
    let original='';
    name.addEventListener('input',()=>{
        if(login.value&&login.value!==original)return;
        const stem=name.value.trim().normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase()
            .replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'').slice(0,32);
        const base=stem.length>=3?stem:(stem||'kid')+'01';
        let choice=base,n=1;
        while(users.some(u=>u.username.toLowerCase()===choice))choice=base+(++n);
        original=name.value.trim()?choice:'';login.value=original;
    });
}
function showForm(title,html,submit,successMessage){
    $('#toast').classList.remove('show');
    $('#modal-content').innerHTML=`<form id="editor">
        <div class="editor-title"><h2 id="editor-heading">${esc(title)}</h2>
            <button type="button" class="secondary" id="cancel">${tr("Annuler")}</button></div>
        <div class="fields">${html}</div>
        <p class="note" id="editor-server-status" role="status" hidden></p>
        <p class="note" role="status" id="form-notice"></p>
        <p class="error" id="form-error" role="alert"></p>
        <div class="actions"><button type="submit">${tr("Enregistrer")}</button></div>
    </form>`;
    const editor=$('#editor'),owner=me;
    const live=()=>me===owner&&modal.open&&$('#editor')===editor&&editor.isConnected;
    formGuidance(editor);
    if(!modal.open)modal.showModal();
    modal.scrollTop=0;
    $('#cancel').onclick=()=>{modal.close();$('#modal-content').replaceChildren();};
    editor.onsubmit=async event=>{
        event.preventDefault();
        const button=editor.querySelector('[type=submit]');
        if(!live()||button.disabled)return;
        if(me?.role==='parent'&&!AdminConnection.current()){
            AdminConnection.apply();void AdminConnection.probe();return;
        }
        editor.querySelector('#form-notice').textContent='';
        editor.querySelector('#form-error').textContent='';
        button.dataset.adminSaving='1';button.disabled=true;
        try{
            if(await submit(new FormData(editor))===false||!live())return;
            modal.close();await render();
            if(me===owner)toast(successMessage||tr("Enregistré"));
        }catch(error){
            if(live())visibleMessage(editor.querySelector('#form-error'),error.message);
        }finally{
            delete button.dataset.adminSaving;button.disabled=false;
            AdminConnection.apply();
        }
    };
    AdminConnection.apply();
}
const on=(f,k)=>f.has(k), s=(f,k)=>String(f.get(k)||''), nullable=(f,k)=>s(f,k)||null;
function editUser(id){const u=users.find(x=>x.id===id)||{name:'',username:'',role:'child',active:true,color:'#356fe2',password_login:false};showForm(id?tr("Modifier le compte"):tr("Nouveau compte"),field('name',tr("Prénom / nom"),input('name',u.name,'text','required maxlength="60"'))+field('username',tr("Identifiant"),input('username',u.username,'text','required pattern="[A-Za-z0-9_.\\-]{3,40}" autocomplete="off"'))+field('role',tr("Rôle"),select('role',id?[[u.role,u.role==='parent'?tr("Parent"):tr("Enfant")]]:[['child',tr("Enfant")]],u.role))+field('color',tr("Couleur"),input('color',u.color,'color'))+field('language',tr('Langue'),select('language',languageChoices(),u.language||language))+profileField(u)+`<div class="full checks" id="password-option">${check('password_login',tr('Autoriser la connexion par mot de passe'),!!u.password_login)}</div>`+field('password',id?tr("Nouveau mot de passe (facultatif)"):tr("Mot de passe parent / facultatif enfant"),input('password','','password',`minlength="8" maxlength="128" autocomplete="new-password"`),true)+`<div class="full checks">${check('active',tr("Compte actif"),u.active)}</div>`,f=>api('/users'+(id?'/'+id:''),id?'PUT':'POST',{name:s(f,'name'),username:s(f,'username'),role:s(f,'role'),color:s(f,'color'),language:s(f,'language'),display_profile:s(f,'role')==='child'?s(f,'display_profile'):'default',password_login:s(f,'role')==='parent'||on(f,'password_login'),password:s(f,'role')==='parent'||on(f,'password_login')?nullable(f,'password'):null,active:on(f,'active')}));const role=$('#f-role'),pw=$('#f-password'),opt=$('#password-option'),cb=opt.querySelector('input');const showPassword=()=>{const parent=role.value==='parent';role.closest('.field').hidden=!id;opt.hidden=parent;$('#profile-option').hidden=parent;$('#f-display_profile').setAttribute('aria-describedby','profile-help');pw.closest('.field').hidden=!parent&&!cb.checked;pw.required=(parent||cb.checked)&&(!id||!u.password_login);if(pw.closest('.field').hidden)pw.value=''};role.onchange=showPassword;cb.onchange=showPassword;showPassword();if(!id)suggestLogin();}
function editRoutine(id){const r=routines.find(x=>x.id===id)||{name:'',start_time:'',position:40,active:true};showForm(id?tr("Modifier la routine"):tr("Nouvelle routine"),field('system_key',routineLabels().type,select('system_key',[['',routineLabels().custom],...routineKeys.map(k=>[k,routineLabels()[k]])],r.system_key||''))+field('name',tr("Nom"),input('name',routineLabel(r),'text','maxlength="80"'),true)+field('start_time',tr("Heure de début"),input('start_time',r.start_time,'time'))+field('position',tr("Ordre"),input('position',r.position,'number','min="0" max="9999" required'))+`<div class="full checks">${check('active',tr("Routine active"),r.active)}</div>`,f=>api('/routines'+(id?'/'+id:''),id?'PUT':'POST',{name:s(f,'system_key')?routineLabels()[s(f,'system_key')]:s(f,'name'),system_key:nullable(f,'system_key'),start_time:nullable(f,'start_time'),position:Number(f.get('position')),active:on(f,'active')}));const kind=$('#f-system_key'),name=$('#f-name');if(kind&&name){const update=()=>{name.disabled=!!kind.value;name.required=!kind.value;if(kind.value)name.value=routineLabels()[kind.value]};kind.onchange=update;update()}}
function editTask(id){if(!users.some(u=>u.role==='child'&&u.active)){toast(tr("Crée d’abord un compte enfant actif."));return}const t=tasks.find(x=>x.id===id)||{routine_id:routines.find(r=>r.active)?.id,title:'',description:'',due_time:'',recurrence:'daily',days:[0,1,2,3,4],start_date:today,end_date:'',mode:'individual',position:Math.max(0,...tasks.filter(x=>x.routine_id===routines.find(r=>r.active)?.id).map(x=>x.position))+10,active:true,user_ids:[]};showForm(id?tr("Modifier la tâche"):tr("Nouvelle tâche"),field('template',tr('Choisir un modèle'),select('template',[['',tr('Tâche personnalisée')],...catalog.tasks.filter(x=>!x.archived||x.key===t.catalog_key).map(x=>[x.key,(x.icon||'')+' '+itemLabel(x)]),...(t.catalog_key&&!catalogItem(t.catalog_key)?[[t.catalog_key,t.title]]:[])],t.catalog_key||''),true)+field('title',tr("Intitulé"),input('title',taskTitle(t),'text','required maxlength="120"'),true)+field('description',tr("Détails (facultatif)"),`<textarea id="f-description" name="description" maxlength="1000" rows="2">${esc(t.description)}</textarea>`,true)+field('routine_id',tr("Routine"),select('routine_id',routines.filter(r=>r.active||r.id===t.routine_id).map(r=>[r.id,routineLabel(r)]),t.routine_id))+field('due_time',tr("Heure limite"),input('due_time',t.due_time,'time'))+field('recurrence',tr("Récurrence"),select('recurrence',[['daily',tr("Tous les jours")],['weekly',tr("Jours sélectionnés")],['once',tr("Une seule fois")]],t.recurrence))+field('mode',tr("Attribution"),select('mode',Object.entries(modeLabel),t.mode))+`<div id="days-field" class="full"><label>${tr("Jours de la semaine")}</label><div class="checks">${weekday.map((d,i)=>check('day'+i,d,t.days.includes(i))).join('')}</div></div>`+field('start_date',tr("À partir du / date unique"),input('start_date',t.start_date,'date','required'))+field('end_date',tr("Jusqu’au (facultatif)"),input('end_date',t.end_date,'date'))+`<div class="full"><label>${tr("Enfants concernés")}</label><div class="checks">${users.filter(u=>u.role==='child'&&(u.active||t.user_ids.includes(u.id))).map(u=>check('user'+u.id,u.name,t.user_ids.includes(u.id))).join('')}</div></div>`+field('position',tr('Position dans la routine'),input('position',t.position,'number','min="0" max="9999" required'))+`<div class="checks">${check('active',tr("Tâche active"),t.active)}</div>`,f=>api('/tasks'+(id?'/'+id:''),id?'PUT':'POST',{title:s(f,'title'),catalog_key:(itemLabel(catalogItem(s(f,'template')))===s(f,'title')||(s(f,'template')===t.catalog_key&&s(f,'title')===t.title))?s(f,'template'):null,description:s(f,'description'),routine_id:Number(f.get('routine_id')),due_time:nullable(f,'due_time'),recurrence:s(f,'recurrence'),mode:s(f,'mode'),days:weekday.map((_,i)=>i).filter(i=>on(f,'day'+i)),start_date:s(f,'start_date'),end_date:nullable(f,'end_date'),position:Number(f.get('position')),active:on(f,'active'),user_ids:users.filter(u=>on(f,'user'+u.id)).map(u=>u.id)}));if(!id)$('#f-routine_id').onchange=e=>{$('#f-position').value=Math.min(9999,Math.max(0,...tasks.filter(x=>x.routine_id===Number(e.target.value)).map(x=>x.position))+10)};const tpl=$('#f-template');tpl.onchange=()=>{const x=catalogItem(tpl.value);if(x)$('#f-title').value=itemLabel(x)};$('#f-title').oninput=()=>{if(itemLabel(catalogItem(tpl.value))!==$('#f-title').value&&!(tpl.value===t.catalog_key&&$('#f-title').value===t.title))tpl.value=''};const r=$('#f-recurrence');const vis=()=>{$('#days-field').hidden=r.value!=='weekly';};r.onchange=vis;vis();}
async function personal(){routines=await api('/routines');showForm(tr("Ma nouvelle tâche"),field('title',tr("À faire"),input('title','','text','required maxlength="120"'),true)+field('routine_id',tr("Routine"),select('routine_id',routines.map(r=>[r.id,routineLabel(r)]),routines[0]?.id))+field('day',tr("Date"),input('day',today,'date',`min="${today}" required`))+field('due_time',tr("Heure limite"),input('due_time','','time')),f=>api('/personal','POST',{title:s(f,'title'),routine_id:Number(f.get('routine_id')),day:s(f,'day'),due_time:nullable(f,'due_time')}));}
main.addEventListener('click',async e=>{const b=e.target.closest('button[data-action]');if(!b||b.disabled||b.hasAttribute('aria-busy'))return;const a=b.dataset.action,id=Number(b.dataset.id)||null;try{if(a==='quick-task')await quickTask(b);else if(a==='edit-user')editUser(id);else if(a==='edit-routine')editRoutine(id);else if(a==='edit-task')editTask(id);else if(a==='personal')await personal();else if(a==='theme')$('#theme').click();else if(a==='focus'){focus=!focus;await render()}else if(a==='select-child'){filter=String(id);await render();$('#filter')?.focus()}else if(a==='refresh')await render();else if(a==='toggle'){b.setAttribute('aria-busy','true');await api('/occurrences/'+id,'PUT',{completed:b.dataset.done==='1'});if(b.dataset.done==='1')soundDone();await render()}else if(a==='archive-task'||a==='archive-routine'){if(await confirmAction(b,[(a==='archive-task'?tasks.find(t=>t.id===id)?.title:routines.find(r=>r.id===id)?.name),tr("Archiver cet élément ? L’historique est conservé.")].filter(Boolean).join('\n'),tr('Archiver'),true)){await api('/'+(a==='archive-task'?'tasks':'routines')+'/'+id,'DELETE');await render();toast(tr("Archivé"));}}else if(a==='backup'){b.disabled=true;try{await downloadBackup()}catch(e){if(!e.stale)throw e;}}}catch(e){toast(e.message)}finally{if(a==='toggle')b.removeAttribute('aria-busy');else b.disabled=false;}});

function pairView(token=''){ $('#header').hidden=true;main.innerHTML=`<section class="card login"><div class="brand"><img class="brand-logo" src="/static/icon-192.png" alt="">KidOnTrack</div><h1>${tr('Associer un appareil')}</h1><form id="pair-form"><label for="pair-token">${tr('Code d’association')}</label><input id="pair-token" value="${esc(token)}" required autocomplete="off" spellcheck="false" maxlength="43"><label for="pair-name">${tr('Nom de l’appareil')}</label><input id="pair-name" value="${esc(browserName())}" maxlength="80" required><p class="error" id="pair-error"></p><button>${tr('Associer')}</button></form><button class="secondary pair-open" id="pair-back">${tr('Annuler')}</button>${recoveryPrompt()}</section>`;bindRecoveryClear();$('#pair-back').onclick=loginView;$('#pair-form').onsubmit=async e=>{e.preventDefault();const b=e.target.querySelector('button');b.disabled=true;try{const v=await authenticate('/pairing/redeem',{token:$('#pair-token').value.trim(),device_name:$('#pair-name').value.trim()});me=v.user;AdminConnection.confirm(me);paired=!!v.paired;today=v.today;historyDay=today;tab='today';await loadLanguage(me.language);await loadOptions();await applyCatalogOverrides();history.replaceState(null,'','/#today');render()}catch(e){if($('#pair-error'))$('#pair-error').textContent=e.message;}finally{b.disabled=false;}};}
async function deviceView(){const ds=await api('/devices'),config=await api('/config');if(me.role==='parent')users=await api('/users');main.innerHTML=hero(tr('Mon espace'),tr('Appareils'),me.name)+ (me.role==='parent'?`<section class="card"><h2>${tr('Associer un appareil')}</h2>${config.pairing_enabled?`<label for="pair-child">${tr('Sélectionne un enfant.')}</label><select id="pair-child">${users.filter(u=>u.role==='child'&&u.active).map(u=>`<option value="${u.id}">${esc(u.name)}</option>`).join('')}</select><label for="pair-duration">${tr("invitation_duration")}</label><select id="pair-duration"><option value="10">10 min</option><option value="60">1 h</option><option value="360">6 h</option><option value="1440">24 h</option></select><p><button id="new-pair" ${users.some(u=>u.role==='child'&&u.active)?'':'disabled'}>${tr('Générer le QR code')}</button></p><div id="pair-result"></div>`:`<p>${tr('HTTPS doit être configuré pour associer un appareil.')}</p>`}</section>`:'')+`<section class="card"><h2>${tr('Appareils connectés')}</h2>${ds.length?ds.map(d=>`<div class="task row"><div class="grow"><h3>${esc(deviceLabel(d,ds))} ${d.current?' · '+tr('Cet appareil'):''}</h3><p class="muted">${esc(d.name)} · ${d.paired?tr('Associé durablement'):tr('Expiration')+' '+esc(new Date(d.expires_at).toLocaleString(language))}</p></div>${d.current||d.user_id===me.id||users.some(u=>u.id===d.user_id&&u.role==='child')?`<button class="danger" data-revoke="${esc(d.device_id)}">${tr('Révoquer')}</button>`:''}</div>`).join(''):`<p>${tr('Aucune session active.')}</p>`}</section>`;if($('#new-pair'))$('#new-pair').onclick=async()=>{const uid=Number($('#pair-child').value);try{const p=await api('/pairing','POST',{user_id:uid,valid_minutes:Number($('#pair-duration').value)});$('#pair-result').innerHTML=`<div class="pair-card">${Installation.qrImage(p)}<p>${tr('invitation_single_use')} ${esc(new Date(p.expires_at).toLocaleString(language))}</p><p>${esc(Installation.scan())}</p><label for="invite-url">${tr('Lien d’invitation')}</label><input id="invite-url" readonly value="${esc(p.url)}"><div class="actions"><button class="secondary" id="copy-invite">${tr('Copier le lien')}</button><button class="secondary" id="mail-invite">${tr('Envoyer par e-mail')}</button></div><label for="pair-copy">${tr('Code d’association')}</label><input id="pair-copy" readonly value="${esc(p.token)}"><button class="secondary" id="pair-cancel">${tr('Annuler le code')}</button></div>`;$('#invite-url').onclick=e=>e.target.select();$('#copy-invite').onclick=async()=>{try{await navigator.clipboard.writeText(p.url);toast(tr('Lien copié'))}catch{$('#invite-url').select()}};$('#mail-invite').onclick=()=>{location.href='mailto:?subject='+encodeURIComponent('KidOnTrack')+'&body='+encodeURIComponent(p.url)};$('#pair-copy').onclick=e=>e.target.select();$('#pair-cancel').onclick=async()=>{try{await api('/pairing/'+uid,'DELETE');$('#pair-result').replaceChildren();toast(tr('Code annulé'))}catch(e){toast(e.message)}}}catch(e){toast(e.message)}};OfflineParent.augmentDevices(ds,config);Installation.pairing();
    main.querySelectorAll('[data-revoke]').forEach(button=>{
        const device=ds.find(d=>d.device_id===button.dataset.revoke);
        if(device)button.onclick=()=>confirmDeviceRevocation(device,deviceLabel(device,ds));
    });
}

// Two installations on the same platform often have the same default name.
function deviceLabel(device,sessions){
    const peers=sessions.filter(other=>other.user_id===device.user_id&&other.device_name===device.device_name);
    if(peers.length<2)return device.device_name;
    const date=device.created_at?' · '+new Date(device.created_at).toLocaleString(language):'';
    const sameTime=peers.some(other=>other.device_id!==device.device_id&&other.created_at===device.created_at);
    return device.device_name+date+(sameTime?' · #'+device.device_id.slice(-6):'');
}

// A confirmed write may succeed even if its editor is dismissed mid-request.
// A late preview must not authorize the previous selection or a new form.
async function reviewPreview(editor,load){
    let dirty=false;
    const changed=()=>{dirty=true;};
    editor.addEventListener('input',changed);
    editor.addEventListener('change',changed);
    try{
        const result=await load();
        if(!editor.isConnected||!modal.open)return null;
        if(dirty){toast(tr('Vérifie les champs du formulaire.'));return null;}
        return result;
    }finally{
        editor.removeEventListener('input',changed);
        editor.removeEventListener('change',changed);
    }
}

// Prevent a misleading cancellation until the server answers.
async function commitReviewedForm(write){
    const submit=$('#editor button[type=submit]'),cancel=$('#cancel');
    const preventDismiss=event=>{if(modal.contains(submit))event.preventDefault();};
    cancel.disabled=true;
    modal.addEventListener('cancel',preventDismiss);
    submit.setAttribute('aria-busy','true');
    try{
        return await write();
    }finally{
        modal.removeEventListener('cancel',preventDismiss);
        submit.removeAttribute('aria-busy');
        cancel.disabled=false;
    }
}

// Embedded web views can silently cancel window.confirm. Use our accessible
// editor so cancellation, server errors and online-only submission stay visible.
function confirmDeviceRevocation(device,label){
    const current=apiGuard();
    const details='<div class="full"><strong dir="auto">'+esc(device.name)+'</strong>'+
        '<p dir="auto">'+esc(label)+'</p>'+
        (device.current?'<p class="note">'+esc(tr('Cet appareil'))+'</p>':'')+'</div>';
    showForm(tr('Révoquer cette session ?'),details,()=>commitReviewedForm(async()=>{
        current();
        await api('/devices/'+encodeURIComponent(device.device_id),'DELETE');
        current();
        if(device.current){
            await sessionExpired();
            return false;
        }
    }),tr('Déconnexion')+' · '+device.name+' · '+label);
    const submit=$('#editor button[type=submit]'),cancel=$('#cancel');
    submit.classList.add('danger');
    submit.textContent=tr('Révoquer');
    submit.before(cancel);
    cancel.focus();
}

// A durable worker lock applies only to its pre-request generation.
async function workerSessionCheck(message){
    if(message?.kind!=='kot-session-check'||!me)return;
    const binding=message.binding;
    if(binding&&binding.generation===apiGeneration()&&binding.id===me.id&&binding.role===me.role){
        await sessionExpired();return;
    }
    const owner=me,current=apiGuard();
    try{
        const value=await api('/me');current();
        if(value.user?.id!==owner.id||value.user?.role!==owner.role||!!value.user?.scoped!==!!owner.scoped)
            await sessionExpired();
    }catch{/* api() handles 401; network failure is not proof of revocation. */}
}
if(!window.__kotNativeVerifiedShell&&'serviceWorker'in navigator)
    navigator.serviceWorker.addEventListener('message',event=>{
        if(event.source?.scriptURL===location.origin+'/sw.js')void workerSessionCheck(event.data);
    });
window.addEventListener('hashchange',()=>{tab=location.hash.slice(1)||'today';render()});
setInterval(()=>{if(me&&!offlineMode&&!modal.open&&!$('#action-confirm')&&!document.hidden&&!$('.departure-bag[aria-busy]')&&!document.activeElement?.closest('#setup-guide,[data-setup-open]')&&!$('.departure-bag :focus-visible')&&['today','history'].includes(tab)&&Date.now()-lastRender>20000)render()},30000);
// An open Tomorrow screen must not keep yesterday's civil-day range indefinitely.
let civilProbe=false;
setInterval(async()=>{
    if(civilProbe||!me||offlineMode||modal.open||$('#action-confirm')||document.hidden||busy||tab!=='extended'||extSection!=='tomorrow')return;
    const owner=me,prior=today,childId=extChild;
    civilProbe=true;
    try{
        const v=await api('/me');
        if(me!==owner||offlineMode||modal.open||$('#action-confirm')||document.hidden||busy||tab!=='extended'||extSection!=='tomorrow'||extChild!==childId||today!==prior)return;
        if(v.user?.id===owner.id&&typeof v.today==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(v.today)&&v.today!==prior){today=v.today;await render();}
    }catch{/* Normal synchronization and explicit reconnect handle network loss. */}
    finally{civilProbe=false;}
},60000);
(async()=>{if((window.__kotIOSNativeTransport||window.__kotAndroidNativeTransport)&&!await KotNativeTransport.ready()){await loadLanguages();await loadLanguage(navigator.language.split('-')[0]).catch(()=>{});main.textContent=tr('offline_storage_error');return}const fragment=location.hash;const pair=fragment.startsWith('#pair=')?fragment.slice(6):'';if(pair)history.replaceState(null,'','/');await OfflineWindow.load();await loadLanguages();await loadCatalog();const preferred=localStorage.getItem('kidontrack-language')||navigator.language.split('-')[0];if(!await loadLanguage(preferred)){localeRecoveryView(preferred);return}try{const v=await api('/me');if(OfflineWindow.isLocked()){const current=apiGuard();await OfflineWindow.recover(v.user,v.paired===true,current);}me=v.user;OfflineWindow.ensureAccount(me,!!v.paired);AdminConnection.confirm(me);paired=!!v.paired;ensureLegacyAccount(me,paired);today=v.today;historyDay=today;tab=location.hash.slice(1)||'today';await loadLanguage(me.language);await loadOptions();await applyCatalogOverrides();await render();}catch(e){if(pair)pairView(pair);else if(e.network&&OfflineParent.get())await OfflineParent.view();else if(e.network&&(OfflineWindow.get()||snapshot()||legacyRecord()?.value.queue.length||legacyRecord()?.value.legacy_conflicts?.length))offlineView();else loginView();}if(!window.__kotNativeVerifiedShell&&'serviceWorker'in navigator&&window.isSecureContext)navigator.serviceWorker.register('/sw.js',{updateViaCache:'none'}).then(reg=>{setInterval(()=>{if(!document.hidden)reg.update().catch(()=>{})},5*60*1000);document.addEventListener('visibilitychange',()=>{if(!document.hidden)reg.update().catch(()=>{})})}).catch(console.warn);})();
