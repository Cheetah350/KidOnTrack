'use strict';
// Administration is online-only. Never store or replay administrative writes.
// The live form is ordinary DOM state; it is lost on navigation or reload.
const AdminConnection=(()=>{
    let account=null, available=false, pending=null, epoch=0, confirmedAt=0;
    const NOTICE={
        en:'KidOnTrack server unavailable. Connect to save changes.',
        fr:'Serveur KidOnTrack indisponible. Connectez-vous pour enregistrer les modifications.',
        nl:'KidOnTrack-server niet beschikbaar. Maak verbinding om wijzigingen op te slaan.',
        de:'KidOnTrack-Server nicht erreichbar. Verbinde dich, um Änderungen zu speichern.'
    };
    const isParent=()=>me?.role==='parent';
    const current=()=>isParent()&&account===me&&available&&performance.now()-confirmedAt<15000;
    const message=()=>NOTICE[language]||NOTICE.en;
    const controls=()=>document.querySelectorAll('#editor button[type="submit"], #look button:not([type]), #look button[type="submit"], #save-order, [data-action="archive-task"], [data-action="archive-routine"], [data-action="backup"], [data-revoke], [data-requires-server]');
    function apply(){
        const blocked=isParent()&&!current();
        // The page banner is behind an open modal and cannot explain a disabled Save.
        for(const id of ['admin-server-status','editor-server-status','action-server-status']){
            const notice=document.getElementById(id);
            if(!notice)continue;
            notice.hidden=!blocked;
            if(blocked&&notice.textContent!==message())notice.textContent=message();
        }
        for(const button of controls()){
            if(blocked){
                if(!button.disabled){
                    button.dataset.adminOffline='1';
                    button.disabled=true;
                }
            }else if(button.dataset.adminOffline==='1'){
                delete button.dataset.adminOffline;
                if(button.dataset.adminSaving!=='1')button.disabled=false;
            }
        }
    }
    function markOnline(user){
        if(!isParent()||user!==me)return;
        account=user;available=true;confirmedAt=performance.now();apply();
    }
    function unavailable(){
        if(!isParent())return;
        // A probe that started before the connection failure must not
        // re-enable a control on the strength of its now-stale response.
        epoch++;pending=null;account=me;available=false;confirmedAt=0;apply();
    }
    function reset(){
        epoch++;pending=null;account=null;available=false;confirmedAt=0;
        const notice=document.getElementById('admin-server-status');
        if(notice)notice.hidden=true;
    }
    async function probe(){
        if(!isParent()||(typeof logoutInProgress!=='undefined'&&logoutInProgress))return false;
        const user=me;
        if(pending&&pending.user===user)return pending.promise;
        const revision=++epoch,currentSession=apiGuard();
        const controller=new AbortController();
        const timer=setTimeout(()=>controller.abort(),4000);
        const promise=(async()=>{
            try{
                const response=await fetch('/api/me',{cache:'no-store',credentials:'same-origin',headers:{'X-KidOnTrack':'1'},signal:controller.signal});
                currentSession();if(revision!==epoch||me!==user)return false;
                if(response.status===401){await sessionExpired();return false;}
                if(!response.ok)throw Error('Server unavailable');
                const result=await response.json();
                currentSession();if(revision!==epoch||me!==user)return false;
                if(result.user?.id!==user.id||result.user?.role!=='parent'||!!result.user.scoped!==!!user.scoped){
                    await sessionExpired();return false;
                }
                markOnline(user);
                if(offlineMode){offlineMode=false;paired=!!result.paired;today=result.today;if(!modal.open)void render();void OfflineWindow.sync();}
                return true;
            }catch(e){
                if(!e.stale&&revision===epoch&&me===user){available=false;confirmedAt=0;apply();}
                return false;
            }finally{
                clearTimeout(timer);
                if(pending?.revision===revision)pending=null;
            }
        })();
        pending={user,revision,promise};
        return promise;
    }
    async function requireOnline(){
        if(!isParent())return;
        const user=me;
        if(!await probe()||me!==user){
            const error=Error(message());error.network=true;throw error;
        }
    }
    function poll(){
        apply();
        if(isParent()&&!document.hidden)void probe();
    }
    // Handles keyboard submission as well as a disabled button. The API guard
    // also covers direct mutations (archive, custody, permissions, imports).
    document.addEventListener('submit',event=>{
        if(isParent()&&event.target.matches('#editor,#look')&&!current()){
            event.preventDefault();event.stopImmediatePropagation();
            apply();toast(message());void probe();
        }
    },true);
    new MutationObserver(apply).observe(document.body,{childList:true,subtree:true});
    window.addEventListener('offline',unavailable);
    window.addEventListener('online',poll);
    document.addEventListener('visibilitychange',poll);
    window.addEventListener('focus',poll);
    setInterval(poll,5000);
    return {apply,confirm:markOnline,unavailable,reset,probe,requireOnline,current};
})();
