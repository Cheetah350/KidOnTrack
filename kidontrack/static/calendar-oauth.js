'use strict';
(async()=>{
    const params=new URLSearchParams(location.search);
    const code=params.get('code'),state=params.get('state');
    history.replaceState(null,'','/calendar-oauth');
    const status=document.querySelector('#oauth-status');
    const lang=(localStorage.getItem('kidontrack-language')||navigator.language||'en').slice(0,2);
    const messages={fr:['Connexion en cours…','Connexion impossible. Réessaie depuis KidOnTrack.'],nl:['Verbinding maken…','Verbinding mislukt. Probeer opnieuw in KidOnTrack.'],de:['Verbindung wird hergestellt…','Verbindung fehlgeschlagen. In KidOnTrack erneut versuchen.'],en:['Connecting…','Connection failed. Retry from KidOnTrack.']};
    let m=messages[lang]||messages.en;
    if(/^[a-z]{2}$/.test(lang)){try{const r=await fetch('/static/locales/'+lang+'.json');if(r.ok){const d=await r.json();m=[d.oauth_connecting||m[0],d.oauth_failed||m[1]]}}catch{}}
    document.documentElement.lang=/^[a-z]{2}$/.test(lang)?lang:'en';
    status.textContent=m[0];
    try{
        if(!code||!state||!window.isSecureContext)throw Error();
        const r=await fetch('/api/calendar/oauth/finish',{method:'POST',headers:{'X-KidOnTrack':'1','Content-Type':'application/json'},body:JSON.stringify({code,state}),cache:'no-store'});
        if(!r.ok)throw Error();
        sessionStorage.setItem('kot-open-calendar','1');
        location.replace('/#extended');
    }catch{status.textContent=m[1];}
})();
