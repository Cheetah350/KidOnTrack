'use strict';
(async()=>{
    const params=new URLSearchParams(location.search);
    const code=params.get('code'),state=params.get('state');
    history.replaceState(null,'','/calendar-oauth');
    const status=document.querySelector('#oauth-status');
    let preferred;try{preferred=localStorage.getItem('kidontrack-language')}catch{}
    const lang=(preferred||navigator.language||'en').slice(0,2);
    const messages={fr:['Connexion en cours…','Connexion impossible. Réessaie depuis KidOnTrack.'],nl:['Verbinding maken…','Verbinding mislukt. Probeer opnieuw in KidOnTrack.'],de:['Verbindung wird hergestellt…','Verbindung fehlgeschlagen. In KidOnTrack erneut versuchen.'],en:['Connecting…','Connection failed. Retry from KidOnTrack.']};
    let m=messages[lang]||messages.en,returned='Authorization received. Return to the KidOnTrack app and select Save.';
    if(/^[a-z]{2}$/.test(lang)){try{const r=await fetch('/static/locales/'+lang+'.json');if(r.ok){const d=await r.json();m=[d.oauth_connecting||m[0],d.oauth_failed||m[1]];returned=d.oauth_native_returned||returned}}catch{}}
    document.documentElement.lang=/^[a-z]{2}$/.test(lang)?lang:'en';
    status.textContent=m[0];
    try{
        const native=window.__kotIOSNativeTransport===true||window.__kotAndroidNativeTransport===true;
        if(!code||!state||(!native&&!window.isSecureContext)||(native&&!await KotNativeTransport.ready()))throw Error();
        const handoff=/^n_[A-Za-z0-9_-]{43}$/.test(state);
        // Browser handoff receive is deliberately unauthenticated.
        const generation=handoff?null:OfflineWindow.captureGeneration();
        if(!handoff&&!generation)throw Error();
        const r=await fetch('/api/calendar/oauth/'+(handoff?'receive':'finish'),{method:'POST',headers:{'X-KidOnTrack':'1','Content-Type':'application/json'},body:JSON.stringify({code,state}),cache:'no-store'});
        if(!handoff&&r.status===401){
            try{await OfflineWindow.lockSession(generation)}catch{/* fallback marker or fail-closed callback */}
            throw Error();
        }
        if(!r.ok)throw Error();
        if(handoff){status.textContent=returned;document.querySelector('main a').hidden=true;return;}
        try{sessionStorage.setItem('kot-open-calendar','1')}catch{}
        location.replace('/#extended');
    }catch{status.textContent=m[1];}
})();
