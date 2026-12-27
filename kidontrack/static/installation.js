'use strict';
// Online only. The setup code never appears in a URL, storage or a queued action.
const Installation=(()=>{
    const labels={
        scan:['Sur le nouvel appareil, ouvrez KidOnTrack et scannez ce QR code dans l’application.',
            'On the new device, open KidOnTrack and scan this QR code in the app.',
            'Open KidOnTrack op het nieuwe apparaat en scan deze QR-code in de app.',
            'Öffne KidOnTrack auf dem neuen Gerät und scanne diesen QR-Code in der App.'],
        first:['Première installation','First setup','Eerste installatie','Ersteinrichtung'],
        create:['Créer mon compte parent','Create my parent account','Mijn ouderaccount maken','Mein Elternkonto erstellen'],
        one:['Code temporaire','Temporary code','Tijdelijke code','Einrichtungscode'],
        intro:['Saisis le code temporaire choisi pendant l’installation pour créer le premier compte parent. Il est valable 24 h et ne sert qu’une fois.',
            'Enter the temporary code from setup to create the first parent account. It works once and expires in 24 hours.',
            'Vul de tijdelijke installatiecode in om het eerste ouderaccount te maken. De code is eenmalig en 24 uur geldig.',
            'Gib den Einrichtungscode ein, um das erste Elternkonto zu erstellen. Er gilt einmalig für 24 Stunden.'],
        choose:['Gardez un mot de passe différent du code, avec au moins 12 caractères.',
            'Choose at least 12 characters. Use a different password from the code.',
            'Kies minstens 12 tekens en gebruik een ander wachtwoord dan de code.',
            'Wähle mindestens 12 Zeichen und ein anderes Passwort als den Code.'],
        repeat:['Confirmer le mot de passe','Confirm password','Wachtwoord bevestigen','Passwort bestätigen'],
        mismatch:['Les deux mots de passe sont différents.','The passwords do not match.','De wachtwoorden verschillen.','Die Passwörter stimmen nicht überein.'],
        invalid:['Vérifiez le code temporaire de l’installation.','Check your temporary setup code.','Controleer de tijdelijke installatiecode.','Überprüfe den Einrichtungscode.'],
        closed:['Installation indisponible. Connectez-vous si un compte existe déjà. Sinon, vérifiez l’adresse ou renouvelez le code dans l’installateur.',
            'Setup is unavailable. Sign in if an account already exists. Otherwise check the address or renew the code in the installer.',
            'Installatie niet beschikbaar. Meld je aan als er al een account is. Controleer anders het adres of vernieuw de code.',
            'Einrichtung nicht verfügbar. Bei vorhandenem Konto bitte anmelden. Sonst Adresse prüfen oder Code erneuern.'],
        secure:['Ouvrez l’adresse sécurisée indiquée par l’installateur. Ne contournez aucun avertissement de sécurité.',
            'Open the secure address shown in the installer. Do not bypass security warnings.',
            'Open het beveiligde adres van de installatie. Negeer geen beveiligingswaarschuwingen.',
            'Öffne die sichere Adresse aus der Installation. Umgehe keine Sicherheitswarnung.'],
        local:['Sur cet ordinateur','On this computer','Op deze computer','Auf diesem Computer'],
        network:['Connexion HTTPS','HTTPS connection','HTTPS-verbinding','HTTPS-Verbindung'],
        renew:['Renouvelez le certificat dans l’assistant du serveur, puis vérifiez-le sur chaque appareil.',
            'Renew the certificate on the server and verify it on each device.',
            'Vernieuw het certificaat op de server en controleer het op elk apparaat.',
            'Erneuere das Zertifikat auf dem Server und prüfe es auf jedem Gerät.'],
        admin:['Mon compte parent','My parent account','Mijn ouderaccount','Mein Elternkonto'],
        check:['Vérifier maintenant','Check now','Nu controleren','Jetzt prüfen'],
        health:['État de KidOnTrack','KidOnTrack status','Status van KidOnTrack','KidOnTrack-Status'],
        online:['Serveur disponible','Server online','Server beschikbaar','Server erreichbar'],
        free:['Espace disponible','Free space','Vrije ruimte','Freier Speicher'],
        paired:['Appareils associés','Linked devices','Gekoppelde apparaten','Verbundene Geräte'],
        share:['Pour ajouter un téléphone, configurez l’accès HTTPS privé dans l’installateur puis rouvrez cette adresse sécurisée.',
            'To add a phone, set up private HTTPS in the installer and reopen the secure address.',
            'Stel privé-HTTPS in via het installatieprogramma en open het beveiligde adres om een telefoon te koppelen.',
            'Richte für ein Telefon privates HTTPS ein und öffne dann die sichere Adresse.'],
        support:['Sauvegarde, restauration et mises à jour','Backups, recovery and updates','Back-ups, herstel en updates','Sicherung, Wiederherstellung und Updates'],
        recover:['Téléchargez une sauvegarde et conservez-la ailleurs. Sur l’appareil qui héberge KidOnTrack, utilisez le guide de votre installation pour restaurer ou mettre à jour. Gardez les données précédentes jusqu’à la vérification.',
            'Download a backup and keep it separately. On the host, follow your installation guide to restore or update. Keep the previous data until you verify the result.',
            'Download een back-up en bewaar die apart. Volg op de server de installatiegids om te herstellen of bij te werken. Bewaar de oude gegevens tot de controle.',
            'Lade eine Sicherung herunter und bewahre sie separat auf. Folge für Wiederherstellung oder Update der Anleitung auf dem Server. Behalte die alten Daten bis zur Prüfung.'],
        expires:['Certificat valable jusqu’au','Certificate valid until','Certificaat geldig tot','Zertifikat gültig bis'],
        pair:['Choisissez un enfant, puis scannez son QR code sur le nouvel appareil connecté au Wi-Fi de la maison.',
            'Choose a child, then scan their QR code with the new device on your home Wi-Fi.',
            'Kies een kind en scan de QR-code met het nieuwe apparaat op je thuisnetwerk.',
            'Wähle ein Kind und scanne den QR-Code mit dem neuen Gerät im Heimnetz.']
    };
    const t=k=>labels[k][({fr:0,en:1,nl:2,de:3})[language]??1];
    const local=()=>['localhost','127.0.0.1','[::1]'].includes(location.hostname);
    const nativeSetup=()=>window.__kotNativeVerifiedShell===true&&
        (window.__kotIOSNativeTransport===true||window.__kotAndroidNativeTransport===true);
    const available=()=>nativeSetup()||(window.isSecureContext&&(location.protocol==='https:'||local())&&!window.__kotNativeVerifiedShell);
    const safe=()=>!me&&!authenticating&&!offlineMode&&!OfflineWindow.get()&&!legacyRecord()?.value;
    // A first visit also gets a 401 and the offline barrier. Keep it in place.
    // Only the two public enrollment requests can run before normal login.
    async function enrollment(body){
        const current=apiGuard();
        if(!safe()||(OfflineWindow.isLocked()&&await OfflineWindow.recoveryOwner()))return {};
        current();
        if(!safe())return {};
        const response=await fetch('/api/installation',{method:body?'POST':'GET',cache:'no-store',redirect:'error',
            headers:{'X-KidOnTrack':'1','Content-Type':'application/json'},body:JSON.stringify(body)});
        const data=await response.json();
        current();
        if(!response.ok){
            const error=Error(typeof data.detail==='string'?tr(data.detail):tr('Vérifie les champs du formulaire.'));
            error.status=response.status;throw error;
        }
        return data;
    }
    function page(title,body){
        main.innerHTML=`<section class="card install-sheet"><div class="brand">
            <img class="brand-logo" src="/static/icon-192.png" alt="">KidOnTrack</div>
            <div class="install-head"><span class="eyebrow">${t('first')}</span>${langSelect(language)}</div>
            <h1>${title}</h1>${body}
            <button type="button" class="secondary" id="install-back">${esc(tr('Connexion'))}</button></section>`;
        $('#install-back').onclick=()=>{
            history.replaceState(null,'','/');
            loginView();
        };
    }
    function closed(message){
        page(t('first'),`<p role="alert">${esc(message)}</p>`);
        $('#language').onchange=async e=>{await loadLanguage(e.target.value);if(e.target.isConnected)void entry(true);};
    }
    async function entry(explicit=false){
        const login=$('#login')||$('.install-sheet');
        if(!login||!safe())return;
        if(!available()){if(explicit)closed(t('secure'));return;}
        try{
            const value=await enrollment();
            if(!login.isConnected||!safe())return;
            if(!value.available){if(explicit)closed(t('closed'));return;}
            if(explicit){form();return;}
            const button=document.createElement('button');
            button.id='first-install';button.type='button';button.textContent=t('first');
            button.onclick=()=>{if(safe()){history.replaceState(null,'','/#setup');form();}};
            login.before(button);
        }catch(e){if(explicit&&!e.stale&&login.isConnected&&safe())closed(e.message);}
    }
    function form(){
        const entryField=(id,label,type,options)=>field(id,label,input(id,'',type,'required '+options));
        page(t('admin'),`<p class="muted">${t('intro')}</p>
            <form id="first-parent" method="post">
            ${entryField('setup-code',t('one'),'password','autocomplete="one-time-code" spellcheck="false" minlength="12" maxlength="256"')}
            <div class="install-names">
            ${entryField('setup-name',tr('Prénom / nom'),'text','autocomplete="name" maxlength="60"')}
            ${entryField('setup-user',tr('Identifiant'),'text','autocomplete="username" minlength="3" maxlength="40" pattern="[A-Za-z0-9_.\\-]{3,40}"')}
            </div><p class="small muted" id="install-help">${t('choose')}</p>
            ${entryField('setup-password',tr('Mot de passe'),'password','aria-describedby="install-help" autocomplete="new-password" minlength="12" maxlength="128"')}
            ${entryField('setup-confirm',t('repeat'),'password','autocomplete="new-password" minlength="12" maxlength="128"')}
            <p class="error" id="install-error" role="alert"></p>
            <button>${t('create')} ${glyph('arrow')}</button></form>`);
        const panel=$('#first-parent'),error=$('#install-error'),lang=$('#language'),back=$('#install-back');
        lang.onchange=async()=>{
            await loadLanguage(lang.value);
            if(!panel.isConnected||!safe()||panel.dataset.sending)return;
            const entered=new FormData(panel);
            form();
            for(const [name,value] of entered)$('#f-'+name).value=value;
            $('#language').focus();
        };
        panel.onsubmit=async event=>{
            event.preventDefault();
            if(!safe()||panel.dataset.sending)return;
            if(!$('#f-setup-name').value.trim()){error.textContent=tr('Vérifie les champs du formulaire.');return;}
            const password=$('#f-setup-password').value,username=$('#f-setup-user').value;
            const code=$('#f-setup-code').value;
            if(Array.from(code).length<12||Array.from(code).length>128||/\s/.test(code)){error.textContent=t('invalid');return;}
            if(password!==$('#f-setup-confirm').value){error.textContent=t('mismatch');return;}
            if(password===code||password.trim().length<12){error.textContent=t('choose');return;}
            error.textContent='';
            panel.dataset.sending='yes';
            const controls=[...panel.elements,lang,back];
            controls.forEach(n=>n.disabled=true);
            let created=false;
            try{
                const result=await enrollment({code,username,password,name:$('#f-setup-name').value,language});
                if(!result.created||!panel.isConnected)return;
                created=true;panel.reset();
                history.replaceState(null,'','/');
                const login=await authenticate('/login',{username,password,device_name:browserName()});
                const v=await api('/me');
                if(!panel.isConnected||login.user.id!==v.user.id||v.user.role!=='parent'||v.user.scoped)throw Error();
                me=v.user;paired=false;today=v.today;historyDay=today;tab='today';
                AdminConnection.confirm(me);
                await loadOptions();await applyCatalogOverrides();
                history.replaceState(null,'','/#today');
                await render();
                await SetupGuide.open();
            }catch(e){
                if(e.stale||!panel.isConnected)return;
                if(created){location.replace('/');return;}
                error.textContent=e.status===403?t('invalid'):e.status===409?t('closed'):
                    e.message==='installation_password'?t('choose'):e.message;
            }finally{
                controls.forEach(n=>n.disabled=false);
                delete panel.dataset.sending;
            }
        };
    }

    async function maintenance(){
        const card=$('#maintenance');
        if(!card||!me||me.role!=='parent'||me.scoped||offlineMode)return;
        card.innerHTML=`<div class="setup-head"><h2>${t('health')}</h2>
            <button class="secondary" id="check-install" data-requires-server>${t('check')}</button></div>
            <div id="install-status" role="status"></div>
            <details><summary>${t('support')}</summary><p>${t('recover')}</p></details>`;
        const backup=$('[data-action="backup"]');
        if(backup){
            const jump=document.createElement('button');
            jump.className='secondary';jump.textContent=backup.textContent+' ↓';
            jump.onclick=()=>{backup.scrollIntoView({block:'center'});backup.focus({preventScroll:true});};
            card.querySelector('details').append(jump);
        }
        const status=$('#install-status'),button=$('#check-install');
        async function refresh(){
            if(button.hasAttribute('aria-busy'))return;
            button.setAttribute('aria-busy','true');
            status.textContent='…';
            try{
                const report=await api('/maintenance');
                if(!card.isConnected)return;
                const number=new Intl.NumberFormat(language,{maximumFractionDigits:1});
                const connection=local()?t('local'):location.protocol==='https:'?t('network'):t('secure');
                const row=(name,value)=>`<div><dt>${esc(name)}</dt><dd>${esc(value)}</dd></div>`;
                status.innerHTML=`<dl>${row(t('online'),report.version)}
                    ${row(t('paired'),report.paired)}${row(t('free'),number.format(report.free_bytes/1073741824)+' GiB')}</dl>
                    <p class="small muted">${esc(connection)} · ${esc(new Date(report.checked_at).toLocaleString(language))}</p>
                    ${report.tls_expires?`<p>${t('expires')} ${esc(fmt(report.tls_expires.slice(0,10)))}</p>`:''}
                    ${report.tls_expires&&Date.parse(report.tls_expires)-Date.parse(report.checked_at)<30*86400000?`<p role="alert">${t('renew')}</p>`:''}
                    ${report.pairing?`<a href="#devices">${esc(tr('Associer un appareil'))} ${glyph('arrow')}</a>`:`<p>${t('share')}</p>`}`;
            }catch(e){if(!e.stale)status.textContent=e.message;}
            finally{button.removeAttribute('aria-busy');}
        }
        button.onclick=refresh;
        await refresh();
    }
    function pairing(){
        const select=$('#pair-child'),parent=$('#parent-pair');
        if(!select||!parent)return;
        const tip=document.createElement('p');
        tip.className='muted';
        tip.textContent=t('pair');
        select.previousElementSibling.before(tip);
        const link=document.createElement('a');
        link.className='pair-parent-link';link.href='#devices';
        link.textContent=parent.textContent;
        link.onclick=e=>{e.preventDefault();parent.scrollIntoView({block:'center'});parent.focus({preventScroll:true});};
        $('#new-pair').parentElement.after(link);
    }
    function qrImage(result){
        // Keep whole pixels per module where CSS round() is available.
        const n=result.qr_modules;
        const size=Number.isInteger(n)&&n>=29&&n<=185
            ? 'width:round(down,min(100%,440px),'+n+'px);' : '';
        const copy=typeof result.qr_text==='string' && result.qr_text.startsWith('KOT1|')
            ? '<details><summary>QR · '+esc(tr('Code d’association'))+'</summary><textarea readonly aria-label="QR" dir="ltr" spellcheck="false">'+esc(result.qr_text)+'</textarea></details>' : '';
        return '<img width="420" height="420" style="display:block;margin:auto;max-width:100%;height:auto;background:white;padding:0;'+size+'" alt="QR code" src="'+esc(result.qr)+'">'+copy;
    }
    return {entry,maintenance,pairing,qrImage,scan:()=>t('scan')};
})();
