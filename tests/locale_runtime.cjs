'use strict';
// Exact production language-loader/API fragments with isolated DOM and HTTP doubles.
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'../kidontrack/static/app.js'),'utf8');
const locale=source.slice(source.indexOf('let localeLoad='),source.indexOf('function browserName('));
const api=source.slice(source.indexOf('function apiGeneration()'),source.indexOf('async function nativeBackup('));
const expiry=source.slice(source.indexOf('async function sessionExpired()'),source.indexOf('function recoveryPrompt()'));
const response=(value,status=200)=>({ok:status>=200&&status<300,status,json:async()=>value});
function harness(fetch){
    const stored=new Map(),nodes=new Map(),document={documentElement:{}};
    const $=key=>{if(!nodes.has(key))nodes.set(key,{setAttribute(){}});return nodes.get(key)};
    const localStorage={getItem:k=>stored.get(k)??null,setItem:(k,v)=>stored.set(k,v)};
    const env={fetch,$,localStorage,document,main:$('main'),esc:String,location:{reload(){}},stored,
        OfflineParent:{cached:()=>undefined},AdminConnection:{unavailable(){},async requireOnline(){}},
        OfflineWindow:{isLocked:()=>env.locked,async lockSession(){env.locked=true;env.locks++;}},
        loginView(){env.logins++},reset:0,locks:0,logins:0,locked:false,queue:['pending']};
    const run=new Function('env',`
        const {fetch,$,localStorage,document,main,esc,location,OfflineParent,OfflineWindow,AdminConnection,loginView}=env;
        let apiSessionEpoch=0;
        function resetSession(preserve){apiSessionEpoch++;me=null;env.reset++;if(!preserve)env.queue=[];}
        function toast(){throw Error('Unexpected storage failure');}
        const F=k=>k;
        const LANGS={en:'English',fr:'Français',nl:'Nederlands',de:'Deutsch'};
        const DRAFT_LANGS=new Set(),ACTIVE_LANGS=new Set(['en','fr','nl','de','es']);
        let language='fr',dict={},routeNames,weekday,modeLabel,me=null;
        const tr=k=>Object.hasOwn(dict,k)?dict[k]:String(k);
        ${locale}
        ${api}
        ${expiry}
        return {loadLanguage,localeRecoveryView,api,setMe:v=>me=v,state:()=>({language,dict,LANGS,DRAFT_LANGS,lang:document.documentElement.lang})};
    `)(env);
    return {env,...run};
}
async function run(){
    const en={'Aujourd’hui':'Today','Déconnexion':'Sign out','keep':'English fallback'};
    const fr={'Aujourd’hui':'Aujourd’hui','Déconnexion':'Déconnexion'};
    let selected=fr,english=en,fail=false;
    const h=harness(async url=>{
        if(url.endsWith('/en.json')){if(!english)throw Error('offline');return response(english)}
        if(fail)throw Error('offline');
        return response(selected);
    });
    assert.equal(await h.loadLanguage('fr'),true);
    assert.equal(h.state().language,'fr');assert.equal(h.state().dict.keep,'English fallback');
    fail=true;
    assert.equal(await h.loadLanguage('fr'),true);
    assert.equal(h.state().language,'en');assert.equal(h.state().dict['Déconnexion'],'Sign out');
    assert.equal(h.env.stored.get('kidontrack-language'),'fr','requested locale retained');
    english=null;
    assert.equal(await h.loadLanguage('fr'),true);assert.equal(h.state().dict.keep,'English fallback');
    english=en;fail=false;selected={'Aujourd’hui':'Hoy',keep:42};
    assert.equal(await h.loadLanguage('es'),true);
    assert.equal(h.state().language,'es');assert.equal(h.state().dict.keep,'English fallback');
    assert.ok(h.state().LANGS.es&&h.state().DRAFT_LANGS.has('es'));
    assert.equal(await h.loadLanguage('ga'),true);assert.equal(h.state().language,'en');
    const empty=harness(async()=>{throw Error('offline')});
    assert.equal(await empty.loadLanguage('fr'),false);
    empty.localeRecoveryView('fr');assert.equal(empty.state().lang,'fr');
    assert.ok(empty.env.main.innerHTML.includes('Réessayer'));
    const delayed=[];const race=harness(url=>new Promise(resolve=>delayed.push({url,resolve})));
    const slow=race.loadLanguage('fr'),fast=race.loadLanguage('en');
    delayed[2].resolve(response(en));assert.equal(await fast,true);
    delayed[0].resolve(response(en));delayed[1].resolve(response(fr));assert.equal(await slow,false);
    assert.equal(race.state().language,'en');
    let status=503;
    const gateway=harness(async()=>response({},status));
    for(const code of [502,503,504]){status=code;await assert.rejects(gateway.api('/me'),e=>e.status===code&&e.network===true)}
    status=503;await assert.rejects(gateway.api('/tasks','POST',{}),e=>e.status===503&&!e.network);
    status=401;gateway.setMe({id:1,role:'child'});
    await assert.rejects(gateway.api('/me'),e=>e.status===401&&!e.network);assert.equal(gateway.env.reset,1);
    assert.equal(gateway.env.locks,1);assert.equal(gateway.env.logins,1);assert.equal(gateway.env.locked,true);
    assert.deepEqual(gateway.env.queue,['pending'],'revocation preserves pending intentions');
    status=403;await assert.rejects(gateway.api('/me'),e=>e.status===403&&!e.network);
    assert.equal(gateway.env.locks,1);
    await assert.rejects(gateway.api('/tasks'),e=>e.message==='Session expirée');
    // Render user-authored text only from the selected language's own field.
    const free=source.split('\n').find(line=>line.startsWith('const freeTextLabel='));
    const taskPresentation=source.slice(source.indexOf('const taskModel='),source.indexOf('const taskTitle='));
    for(const language of ['fr','nl','de']){
        const {taskDescription}=new Function('language','catalogItem',taskPresentation+'\nreturn {taskDescription};')(language,()=>null);
        const original={description:'Original instruction',catalog_snapshot:null};
        assert.equal(taskDescription(original),'Original instruction');
        assert.equal(taskDescription({...original,catalog_snapshot:JSON.stringify({manual_text:{fr:{description:'Consigne'}}})}),language==='fr'?'Consigne':'Original instruction');
    }
    const counts=source.slice(source.indexOf('function localizedCount('),source.indexOf('// Explicit system identity'));
    for(const code of ['en','fr','nl','de','es']){
        const dict=JSON.parse(fs.readFileSync(path.join(__dirname,'../kidontrack/static/locales/'+code+'.json'),'utf8'));
        const {freeTextLabel,localizedCount}=new Function('language','dict',free+'\n'+counts+'\nreturn {freeTextLabel,localizedCount};')(code,dict);
        assert.equal(freeTextLabel({title:'Original',text_variants:{nl:'Vertaling'}}),code==='nl'?'Vertaling':'Original');
        assert.equal(freeTextLabel({body:'Source',text_variants:Object.create({[code]:'Inherited'})},'body'),'Source');
        for(const count of [0,1,2,1000]){
            const locale=code==='es'?'en':code;
            const form=new Intl.PluralRules(locale).select(count)==='one'?'one':'other';
            assert.equal(localizedCount('event_count',count),dict['event_count_'+form].replace('{count}',new Intl.NumberFormat(locale).format(count)));
        }
    }
    console.log('Locale fallback, missing resources, retired locale, concurrent loading and read-only gateway recovery: PASS');
}
run().catch(e=>{console.error(e);process.exitCode=1});
