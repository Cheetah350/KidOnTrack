'use strict';
// Weather UI is shared by PWA and native WebViews. The 38 beta locales
// deliberately use the reviewed English source until individually reviewed.
const WEATHER_TEXT={
en:['Weather','Choose a town or postal code (not a street address). Open-Meteo receives the search text and approximate town coordinates.','Town / postal code','Search','Choose a result','No matching towns','Show minimum / maximum','Show clothing suggestions','Disable weather','No homes yet. Create a home in the planner first.','Weather unavailable','Last forecast','Clear','Clear night','Partly cloudy','Cloudy','Fog','Rain','Snow','Thunderstorm','Hat and gloves','Warm coat','Sweater or jacket','Light clothes','Cap and water bottle','Raincoat','Source: Open-Meteo','Weather search busy. Try again shortly.','Weather is optional and off by default.'],
fr:['Météo','Choisis une commune ou un code postal (pas une adresse). Open-Meteo reçoit la recherche et les coordonnées approximatives de la commune.','Commune / code postal','Rechercher','Choisir un résultat','Aucune commune trouvée','Afficher les températures min. / max.','Afficher les conseils vestimentaires','Désactiver la météo','Aucun foyer. Crée d’abord un foyer dans le planning.','Météo indisponible','Dernière prévision','Ensoleillé','Nuit dégagée','Éclaircies','Couvert','Brouillard','Pluie','Neige','Orage','Bonnet et gants','Manteau chaud','Pull ou veste','Vêtements légers','Casquette et gourde','Imperméable','Source : Open-Meteo','Recherche météo occupée. Réessaie dans un instant.','La météo est facultative et désactivée par défaut.'],
nl:['Weer','Kies een gemeente of postcode (geen straatadres). Open-Meteo ontvangt de zoekterm en de geschatte coördinaten van de gemeente.','Gemeente / postcode','Zoeken','Kies een resultaat','Geen gemeenten gevonden','Minimum / maximum tonen','Kledingadvies tonen','Weer uitschakelen','Nog geen thuislocaties. Maak eerst een thuislocatie in de planner.','Weer niet beschikbaar','Laatste voorspelling','Zonnig','Heldere nacht','Halfbewolkt','Bewolkt','Mist','Regen','Sneeuw','Onweer','Muts en handschoenen','Warme jas','Trui of jas','Lichte kleding','Pet en drinkfles','Regenjas','Bron: Open-Meteo','Zoeken naar weer is bezig. Probeer het zo opnieuw.','Het weer is optioneel en standaard uitgeschakeld.'],
de:['Wetter','Wähle einen Ort oder eine Postleitzahl (keine Straßenadresse). Open-Meteo erhält den Suchbegriff und die ungefähren Ortskoordinaten.','Ort / Postleitzahl','Suchen','Ergebnis auswählen','Keine Orte gefunden','Minimum / Maximum anzeigen','Kleidungstipps anzeigen','Wetter deaktivieren','Noch keine Haushalte. Erstelle zuerst einen Haushalt im Planer.','Wetter nicht verfügbar','Letzte Vorhersage','Sonnig','Klare Nacht','Teilweise bewölkt','Bewölkt','Nebel','Regen','Schnee','Gewitter','Mütze und Handschuhe','Warmer Mantel','Pullover oder Jacke','Leichte Kleidung','Kappe und Trinkflasche','Regenjacke','Quelle: Open-Meteo','Wettersuche beschäftigt. Versuche es gleich erneut.','Das Wetter ist optional und standardmäßig deaktiviert.']
};
const WT_KEYS=['title','privacy','query','search','choose','empty','range','advice','disable','nohomes','unavailable','stale','sun','moon','partly','cloud','fog','rain','snow','storm','freeze','cold','cool','warm','hot','wet','source','busy','optin'];
function wt(key){return (WEATHER_TEXT[language]||WEATHER_TEXT.en)[WT_KEYS.indexOf(key)]||key}
// Original local SVG artwork; no remote assets or platform-dependent emoji.
const WEATHER_ICONS={"sun":"<circle cx=\"24\" cy=\"24\" r=\"10\" fill=\"#f9b536\"/><path d=\"M24 3v6m0 30v6M3 24h6m30 0h6M9 9l4 4m22 22 4 4M9 39l4-4m22-22 4-4\" stroke=\"#f9b536\" stroke-width=\"3\" stroke-linecap=\"round\"/>","moon":"<path d=\"M32 5A19 19 0 1 0 43 33 18 18 0 0 1 32 5Z\" fill=\"#9aaee4\"/><path d=\"M39 7v8m-4-4h8\" stroke=\"#f9b536\" stroke-width=\"2\" stroke-linecap=\"round\"/>","partly":"<circle cx=\"16\" cy=\"15\" r=\"9\" fill=\"#f9b536\"/><path d=\"M16 2v3M3 15h3M6 5l3 3M26 5l-3 3\" stroke=\"#f9b536\" stroke-width=\"2.5\" stroke-linecap=\"round\"/><path d=\"M15 38a8 8 0 0 1-1-16 12 12 0 0 1 23-1 9 9 0 0 1 0 17Z\" fill=\"#afc7df\" stroke=\"#6b8eb2\" stroke-width=\"1.5\"/>","cloud":"<path d=\"M12 36a9 9 0 0 1-1-18 13 13 0 0 1 25 0 9 9 0 0 1 0 18Z\" fill=\"#b9cddd\" stroke=\"#7896b3\" stroke-width=\"1.5\"/>","fog":"<path d=\"M12 26a8 8 0 0 1 0-16 11 11 0 0 1 22 0 8 8 0 0 1 0 16Z\" fill=\"#b9cddd\" stroke=\"#7896b3\" stroke-width=\"1.5\"/><path d=\"M6 32h36M10 38h28M16 44h16\" stroke=\"#7896b3\" stroke-width=\"3\" stroke-linecap=\"round\"/>","rain":"<path d=\"M12 29a9 9 0 0 1-1-18 13 13 0 0 1 25 0 9 9 0 0 1 0 18Z\" fill=\"#a5bdd6\" stroke=\"#6b8eb2\" stroke-width=\"1.5\"/><path d=\"m15 34-4 9m15-9-4 9m15-9-4 9\" stroke=\"#498ed2\" stroke-width=\"3\" stroke-linecap=\"round\"/>","snow":"<path d=\"M12 28a9 9 0 0 1-1-18 13 13 0 0 1 25 0 9 9 0 0 1 0 18Z\" fill=\"#b9cddd\" stroke=\"#7896b3\" stroke-width=\"1.5\"/><g stroke=\"#77b8dc\" stroke-width=\"2\" stroke-linecap=\"round\"><path d=\"M13 33v10m-5-5h10m-9-4 8 8m0-8-8 8M34 33v10m-5-5h10m-9-4 8 8m0-8-8 8\"/></g>","storm":"<path d=\"M12 28a9 9 0 0 1-1-18 13 13 0 0 1 25 0 9 9 0 0 1 0 18Z\" fill=\"#899ab9\" stroke=\"#687c9f\" stroke-width=\"1.5\"/><path d=\"m25 24-9 13h8l-3 10 14-16h-9l4-7Z\" fill=\"#f9b536\" stroke=\"#ba7b1d\" stroke-width=\"1\"/>"};
function weatherIcon(code){return '<svg viewBox="0 0 48 48" width="48" height="48" aria-hidden="true" focusable="false">'+WEATHER_ICONS[code]+'</svg>'}
const WEATHER_ADVICE=['freeze','cold','cool','warm','hot','wet'];
function weatherMarkup(value,offline=false){
    if(!value||!Object.hasOwn(WEATHER_ICONS,value.icon)||!Number.isFinite(value.temperature)||!Number.isFinite(value.fetched))return '';
    const age=Date.now()/1000-value.fetched;
    if(age< -60||age>=21600)return '';
    const stale=offline||value.stale||age>=1800;
    const range=!stale&&Number.isFinite(value.min)&&Number.isFinite(value.max);
    const tips=!stale&&Array.isArray(value.advice)?value.advice.filter(x=>WEATHER_ADVICE.includes(x)).map(wt):[];
    const time=new Date(value.fetched*1000).toLocaleString(language,{dateStyle:'short',timeStyle:'short'});
    return '<div class="weather-display"><div class="weather-main"><span class="weather-icon" role="img" aria-label="'+esc(wt(value.icon))+'">'+weatherIcon(value.icon)+'</span><strong>'+esc(String(value.temperature))+' °C</strong></div>'+
        (range?'<div class="small">'+esc(String(value.min))+'° / '+esc(String(value.max))+'°</div>':'')+
        (stale?'<div class="small muted">'+esc(wt('stale'))+' · '+esc(time)+'</div>':'')+
        (tips.length?'<div class="weather-tips small">'+esc(tips.join(' · '))+'</div>':'')+
        '<div class="small muted">'+esc(wt('source'))+'</div></div>';
}
async function loadChildWeather(target,uid,day){
    try{
        const value=(await api('/weather/today')).weather;
        if(!target.isConnected||me?.id!==uid||tab!=='today')return;
        target.innerHTML=weatherMarkup(value);
        const old=snapshot();
        if(old?.user.id===uid&&old.day===day&&paired&&extOptions.offline){
            // Never store coordinates or the home label. Respect the existing opt-in
            // offline snapshot, and do not refresh its age or overwrite queued tasks.
            if(value&&!value.stale)old.weather=value;else delete old.weather;
            saveSnapshot(old);
        }
    }catch{ /* Weather must never prevent ordinary tasks from loading. */ }
}
async function weatherSettings(target){
    try{
        const homes=await api('/weather/settings');
        if(!target.isConnected)return;
        target.innerHTML='<h2>'+esc(wt('title'))+'</h2><p class="muted">'+esc(wt('optin'))+' '+esc(wt('privacy'))+'</p>'+
            (homes.length?homes.map(h=>'<div class="weather-home"><strong>'+esc(h.child_name)+' · '+esc(h.name)+'</strong><p class="muted small">'+esc(h.label||wt('optin'))+'</p><div class="actions"><button class="secondary" type="button" data-weather-edit="'+h.id+'">'+esc(tr('Modifier'))+'</button>'+
            (h.label?'<button class="secondary" type="button" data-weather-disable="'+h.id+'">'+esc(wt('disable'))+'</button>':'')+'</div></div>').join(''):'<p class="muted">'+esc(wt('nohomes'))+'</p>')+
            '<p class="small muted">'+esc(wt('source'))+'</p>';
        target.querySelectorAll('[data-weather-edit]').forEach(b=>b.onclick=()=>weatherEditor(homes.find(h=>h.id===Number(b.dataset.weatherEdit))));
        target.querySelectorAll('[data-weather-disable]').forEach(b=>b.onclick=async()=>{b.disabled=true;try{await api('/weather/settings/'+Number(b.dataset.weatherDisable),'DELETE');await weatherSettings(target)}catch(e){toast(e.message);b.disabled=false}});
    }catch{if(target.isConnected)target.textContent=wt('unavailable')}
}
function weatherEditor(home){
    let choices=home.label?[{label:home.label,lat:home.lat,lon:home.lon}]:[];
    showForm(wt('title')+' · '+home.name,
        '<p class="full muted">'+esc(wt('privacy'))+'</p>'+
        field('weather_query',wt('query'),input('weather_query','','text','maxlength="80" autocomplete="off"'))+
        '<div class="field"><button type="button" id="weather-search" class="secondary">'+esc(wt('search'))+'</button></div>'+
        '<div class="field full"><label for="weather-choice">'+esc(wt('choose'))+'</label><select id="weather-choice" required></select><p id="weather-search-status" class="muted small" role="status"></p></div>'+
        '<div class="full checks">'+check('weather_range',wt('range'),home.show_range!==0)+check('weather_advice',wt('advice'),!!home.advice)+'</div>',
        f=>{
            const place=choices[Number($('#weather-choice').value)];
            if(!place)return false;
            return api('/weather/settings/'+home.id,'PUT',{...place,show_range:f.has('weather_range'),advice:f.has('weather_advice')});
        });
    const result=$('#weather-choice'),status=$('#weather-search-status'),searchButton=$('#weather-search'),submit=$('#editor button[type="submit"]');
    function options(){
        result.innerHTML=choices.map((p,i)=>'<option value="'+i+'">'+esc(p.label)+'</option>').join('');
        submit.disabled=!choices.length;
    }
    options();
    searchButton.onclick=async()=>{
        const query=$('#f-weather_query').value.trim();
        if(query.length<2)return;
        searchButton.disabled=true;status.textContent='';submit.disabled=true;
        try{
            const places=await api('/weather/search','POST',{query,language});
            if(!result.isConnected||!modal.open)return;
            choices=places;options();if(!choices.length)status.textContent=wt('empty');
        }catch(e){
            if(result.isConnected){status.textContent=e.message==='Weather search busy'?wt('busy'):wt('unavailable');options()}
        }finally{searchButton.disabled=false}
    };
}
