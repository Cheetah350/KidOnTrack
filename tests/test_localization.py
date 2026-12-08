from pathlib import Path
import json
from xml.etree import ElementTree as ET
from kidontrack.localization import LANGUAGES,message
from test_app import clients,create_child,child,make_task,items
from kidontrack import db

ROOT=Path(__file__).resolve().parents[1]
def test_locale_registry_and_native_resources():
    static=ROOT/'kidontrack/static'
    keys=set(json.loads((static/'locales/en.json').read_text()))
    catalog=json.loads((static/'catalog.json').read_text())
    for lang in LANGUAGES:
        data=json.loads((static/'locales'/f'{lang}.json').read_text())
        assert set(data)==keys and all(isinstance(v,str) and v.strip() for v in data.values()),lang
        for model in [*catalog['categories'].values(),*catalog['tasks'],*catalog['courses']]:
            assert lang in model['labels'] and model['labels'][lang]
        android=ROOT/'mobile/android/app/src/main/res'/('values' if lang=='en' else 'values-'+lang)/'strings.xml'
        ios=ROOT/'mobile/ios/Shared'/f'{lang}.lproj/Localizable.strings'
        assert android.is_file() and ios.is_file(),lang
        ET.parse(android)
    assert message('unknown','push_reminder_text')=='You have a KidOnTrack reminder.'

def test_language_preference_and_catalog_validation(clients):
    p=clients;uid=create_child(p,'Alex');alex=child('Alex')
    for code in sorted(LANGUAGES):
        r=alex.put('/api/preferences',json={'language':code});assert r.status_code==200,(code,r.text)
        assert alex.get('/api/me').json()['user']['language']==code
        assert message(code,'push_reminder_text')
    assert alex.put('/api/preferences',json={'language':'xx'}).status_code==422
    with db.tx() as c:assert c.execute('SELECT name FROM users WHERE id=?',(uid,)).fetchone()[0]=='Alex'
    r=p.post('/api/planner/catalog',json={'kind':'task','labels':{code:'Custom label' for code in LANGUAGES}})
    assert r.status_code==200,r.text


def test_all_european_language_targets_installed():
    targets=json.loads((ROOT/'scripts/european-locales.json').read_text())
    assert len(targets['eu'])==23
    assert len(targets['names'])==34
    assert LANGUAGES==set(targets['names'])


# Known unsafe model-output fragments are forbidden in shipped resources.
# This is a regression denylist, not proof of semantic/linguistic quality.
import re
BAD_DRAFT=re.compile(r'brazzers|pornhub|xvideos|inexperienced|fuck|pornograph|გამოგზავნილია:|Հիմնական հոդված՝',re.I)
SENSITIVE=re.compile(r'delete|remove|revoke|archive|password|restore|permission|consent|confirm|cancel|disconnect|overlap|security|reset|overwrite|pair|access|erase|private|backup|credential|sign out|log out|unauthori|forbidden|expired|authentication|administrator|read.only',re.I)
REVIEWED_KEYS={
    'Révoquer cette session ?', 'Archiver cet élément ? L’historique est conservé.',
    'confirm_remove','occ_confirm_cancel','calendar_disconnect_confirm','manual_allow_overlap',
    'Mot de passe','Annuler','Supprimer','Archiver',
}
NAVIGATION_REVIEWED_KEYS={"Aujourd’hui", "Tâches", "Routines", "Comptes", "Historique", "Paramètres", "Agenda", "Catalogue", "Appareils", "Bonjour", "Connexion", "Identifiant", "Se connecter", "Déconnexion", "Enregistrer", "Tableau de bord", "Modifier", "Terminer", "Enfant", "Parent", "Langue", "family_tools"}
DAILY_REVIEWED_KEYS = ["tomorrow","next_departure","great_job","ready","departed","reward_new","reward_label","reward_target","reward_granted","reward_achieved","reward_in_progress","reward_grant","reward_request","reward_requested","reward_empty","push_reminder_text","push_snooze_10"]
OFFLINE_EDITORIAL_KEYS={'Mode focus','timer','offline','offline_storage_error','pending_sync','reconnect','clear_local','sync_conflict','synced','start_timer','sync_now','offline_no_equipment','offline_choose_day'}
REVIEWED_KEYS |= NAVIGATION_REVIEWED_KEYS | set(DAILY_REVIEWED_KEYS) | OFFLINE_EDITORIAL_KEYS
QUARANTINED={'ga','is','hy','ka','cy','gd','az','be'}
CATALOG_REVIEWED_KEYS=set(["dishwasher","load_dishwasher","set_table","clear_table","room","bed","bag","empty_bag","homework","get_dressed","teeth","shower","breakfast","bottle","feed_pet","rain"])

def test_locale_safety_regressions_and_explicit_fallback():
    static=ROOT/'kidontrack/static'
    registry=json.loads((static/'locales/manifest.json').read_text())['languages']
    english=json.loads((static/'locales/en.json').read_text())
    catalog=json.loads((static/'catalog.json').read_text())
    assert not {row['code'] for row in registry if row.get('fallback')=='en'}
    assert not LANGUAGES & QUARANTINED
    review=json.loads((ROOT/'tests/fixtures/rc1-backup-editorial.json').read_text(encoding='utf-8'))
    reviewed=review['values']
    assert review['review_commit']=='c85420f4fba564a80395a78379aede3210664ece'
    assert set(reviewed)=={row['code'] for row in registry if row['status']=='machine-draft'}
    expected_keys=["Connexion au serveur indisponible. Réessaie lorsque le réseau revient.","Sauvegarde","Télécharger la sauvegarde","Sauvegarde impossible","Sauvegarde téléchargée","Révoquer","Révoquer cette session ?","Session expirée"]
    assert all(set(values)==set(expected_keys) for values in reviewed.values())
    previous=json.loads((ROOT/'tests/fixtures/rc1-prior-editorial.json').read_text(encoding='utf-8'))
    assert previous['review_baseline']=='acac3cc65f1d86a707fdf8590652f123b561f9c9'
    prior=previous['values']
    assert set(prior)==set(reviewed)
    for lang,values in prior.items():
        assert not set(values)&set(reviewed[lang])
        assert all(key in english and value!=english[key] for key,value in values.items())
    assert sum(map(len,prior.values()))==116
    # Exact admission of this narrowly reviewed group-archive confirmation.
    archive_rows=[line.split('\t') for line in (ROOT/'tests/fixtures/rc1-stay-archive-editorial.tsv').read_text(encoding='utf-8').splitlines()]
    archive={code:{'batch_archive_title':title,'batch_archive_help':help} for code,title,help in archive_rows}
    assert len(archive_rows)==len(archive)==34 and set(archive)==LANGUAGES
    for row in registry:
        lang=row['code']
        data=json.loads((static/'locales'/f'{lang}.json').read_text())
        for key,value in data.items():
            assert not BAD_DRAFT.search(value),(lang,key)
            if key in archive[lang]:
                assert value==archive[lang][key],(lang,key)
            elif row['status']=='machine-draft':
                # Exact language/key/value admission for this limited review;
                # no broad exemption for all backup or authorization wording.
                if key in reviewed[lang]:
                    assert value==reviewed[lang][key],(lang,key)
                elif key in prior[lang]:
                    assert value==prior[lang][key],(lang,key)
                elif key not in REVIEWED_KEYS and SENSITIVE.search(key+' '+english[key]):
                    assert value==english[key],(lang,key)
        if row['status']=='machine-draft':
            for key in ('Télécharge une copie de la base de données. Elle contient des données privées et les empreintes des mots de passe. Conserve-la dans un emplacement protégé.',
                        'offline_warning','offline_extended_warning','offline_tasks_readonly',
                        'reward_confirm_grant','Calendar consent requires offline access','oauth_native_instructions'):
                assert data[key]==english[key],(lang,key)
        assert data['Annuler']!=data['Supprimer'],lang
        for model in [*catalog['categories'].values(),*catalog['tasks'],*catalog['courses']]:
            label=model['labels'][lang]
            assert not BAD_DRAFT.search(label),(lang,model.get('key'))
            if row['status']=='machine-draft' and model.get('key') not in CATALOG_REVIEWED_KEYS:
                assert label==model['labels']['en']
        android=ROOT/'mobile/android/app/src/main/res'/('values' if lang=='en' else 'values-'+lang)/'strings.xml'
        ios=ROOT/'mobile/ios/Shared'/f'{lang}.lproj/Localizable.strings'
        assert not BAD_DRAFT.search(android.read_text()),lang
        assert not BAD_DRAFT.search(ios.read_text()),lang

def test_native_draft_destructive_prompts_use_verified_source():
    android=ROOT/'mobile/android/app/src/main/res'
    ios=ROOT/'mobile/ios/Shared'
    def resources(path):
        return {n.attrib['name']:n.text for n in ET.parse(path).getroot()}
    en=resources(android/'values/strings.xml')
    keys={'bad_invitation','forget_server','confirm_forget','erase','erasing','erase_failed','disable_reminders','enable_reminders'}
    en_ios=(ios/'en.lproj/Localizable.strings').read_text().splitlines()
    required=[line for line in en_ios if re.search(r'erase|forget|reminders|valid https',line.split(' = ')[0],re.I)]
    for lang in LANGUAGES-{'fr','nl','en','de'}:
        data=resources(android/f'values-{lang}/strings.xml')
        assert all(data[k]==en[k] for k in keys),lang
        contents=(ios/f'{lang}.lproj/Localizable.strings').read_text().splitlines()
        assert all(line in contents for line in required),lang


def test_placeholder_integrity_and_control_characters_all_web_locales():
    root=ROOT/'kidontrack/static/locales'
    en=json.loads((root/'en.json').read_text())
    placeholders=re.compile(r'\{[^{}]+\}|%(?:\d+\$)?[sdif@]')
    unsafe_controls=re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\u202a-\u202e\u2066-\u2069]')
    for code in LANGUAGES:
        data=json.loads((root/f'{code}.json').read_text())
        for key,value in data.items():
            assert sorted(placeholders.findall(value))==sorted(placeholders.findall(en[key])),(code,key)
            assert not unsafe_controls.search(value),(code,key)
        assert data['Se connecter']!=data['Déconnexion'],code
        assert data['Tâches']!=data['Routines'],code
        assert data['Paramètres']!=data['Comptes'],code
        assert data['Terminer']!=data['Annuler'],code

def test_daily_and_notification_editorial_pass():
    root=ROOT/'kidontrack/static/locales'
    en=json.loads((root/'en.json').read_text())
    for code in LANGUAGES-{'fr','nl','en','de'}:
        data=json.loads((root/f'{code}.json').read_text())
        assert all(data[k]!=en[k] for k in DAILY_REVIEWED_KEYS if k!='reward_in_progress'),code
        for key in ('offline_warning','offline_extended_warning','offline_tasks_readonly','push_explain','reward_explain'):
            assert data[key]==en[key],(code,key)
        assert data['reward_new']!=data['reward_empty'],code
        assert data['ready']!=data['departed'],code
        assert 'KidOnTrack' in data['push_reminder_text'],code
        assert '10' in data['push_snooze_10'],code
        for key,value in data.items():
            assert not re.search(r'([^\W\d_]{2,})(?:[\s,.;]+\1){2,}',value,re.I),(code,key)


def test_catalog_daily_actions_remain_distinct():
    catalog=json.loads((ROOT/'kidontrack/static/catalog.json').read_text())
    by={x['key']:x for x in catalog['tasks']}
    for code in LANGUAGES:
        for a,b in [('dishwasher','load_dishwasher'),('set_table','clear_table'),('bag','empty_bag')]:
            assert by[a]['labels'][code]!=by[b]['labels'][code],(code,a,b)

def test_native_daily_labels_and_explicit_safe_fallback():
    from scripts.audit_localization import android,ios
    a=android('en');i=ios('en')
    localized_a={'invitation','connect','device_settings','departure_reminder'}
    localized_i={'HTTPS address or invitation link','Connect','Departure soon','Daily progress and next departure'}
    for code in LANGUAGES-{'fr','nl','en','de'}:
        aa=android(code);ii=ios(code)
        assert aa.keys()==a.keys() and ii.keys()==i.keys(),code
        assert all(aa[k]==a[k] for k in a.keys()-localized_a),code
        assert all(ii[k]==i[k] for k in i.keys()-localized_i),code
        assert aa['connect']!=a['connect'],code
        assert 'HTTPS' in aa['invitation'] and 'HTTPS' in ii['HTTPS address or invitation link'],code
        assert aa['departure_reminder']==ii['Departure soon'],code

def test_full_localization_inventory():
    from scripts.audit_localization import report
    result=report()
    assert result['totals']['languages']==34
    failures=[g for row in result['locales'] for g in row['groups'].values() if g['errors']]
    assert not failures,failures


def test_weather_inventory_includes_effective_fallbacks():
    from scripts.audit_localization import report
    rows={row['code']:row for row in report()['locales']}
    assert set(rows)==LANGUAGES
    for code,row in rows.items():
        weather=row['groups']['weather']
        assert weather['entries']==29 and not weather['errors']
        if code not in {'fr','nl','en','de'}:
            assert weather['equal_to_english']==29

def test_only_active_locales_shipped():
    static=ROOT/'kidontrack/static'
    registry=json.loads((static/'locales/manifest.json').read_text())['languages']
    assert len(registry)==34
    assert sum(row['status']=='baseline' for row in registry)==4
    assert sum(row['status']=='machine-draft' for row in registry)==30
    assert not LANGUAGES & QUARANTINED
    assert {p.stem for p in (static/'locales').glob('*.json')}-{'manifest'}==LANGUAGES
    catalog=json.loads((static/'catalog.json').read_text())
    for model in [*catalog['categories'].values(),*catalog['tasks'],*catalog['courses']]:
        assert set(model['labels'])==LANGUAGES
    android=ROOT/'mobile/android/app/src/main/res'
    assert {p.parent.name.removeprefix('values-') for p in android.glob('values-*/strings.xml')}==LANGUAGES-{'en'}
    assert {p.parent.stem for p in (ROOT/'mobile/ios/Shared').glob('*.lproj/Localizable.strings')}==LANGUAGES
    config=ET.parse(android/'xml/locales.xml').getroot()
    assert {node.attrib['{http://schemas.android.com/apk/res/android}name'] for node in config}==LANGUAGES

def test_retired_preferences_only_fall_back_to_english(clients):
    p=clients;uid=create_child(p,'Alex');other=create_child(p,'Casey')
    alex=child('Alex');casey=child('Casey')
    assert casey.put('/api/preferences',json={'language':'es'}).status_code==200
    task_id,_=make_task(p,[uid])
    occurrence=items(alex)[0]
    assert alex.put('/api/occurrences/'+str(occurrence['id']),json={'completed':True}).status_code==200
    with db.tx(snapshot=True) as c:
        identities=[tuple(r) for r in c.execute('SELECT id,username,name,role,password_hash FROM users ORDER BY id')]
        task=tuple(c.execute('SELECT * FROM tasks WHERE id=?',(task_id,)).fetchone())
        completion=tuple(c.execute('SELECT id,task_id,completed_at,completed_by FROM occurrences WHERE id=?',(occurrence['id'],)).fetchone())
    for code in sorted(QUARANTINED):
        assert alex.put('/api/preferences',json={'language':code}).status_code==422
        assert alex.get('/static/locales/'+code+'.json').status_code==404
        with db.tx(True) as c:
            c.execute('UPDATE users SET language=? WHERE id=?',(code,uid))
        db.init()
        assert alex.get('/api/me').json()['user']['language']=='en'
        assert casey.get('/api/me').json()['user']['language']=='es'
        assert message(code,'push_reminder_text')==message('en','push_reminder_text')
    with db.tx() as c:
        assert c.execute('SELECT name FROM users WHERE id=?',(uid,)).fetchone()[0]=='Alex'
        assert c.execute('SELECT name FROM users WHERE id=?',(other,)).fetchone()[0]=='Casey'
        assert c.execute('PRAGMA user_version').fetchone()[0]==21
        assert [tuple(r) for r in c.execute('SELECT id,username,name,role,password_hash FROM users ORDER BY id')]==identities
        assert tuple(c.execute('SELECT * FROM tasks WHERE id=?',(task_id,)).fetchone())==task
        assert tuple(c.execute('SELECT id,task_id,completed_at,completed_by FROM occurrences WHERE id=?',(occurrence['id'],)).fetchone())==completion
        assert c.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
        assert not c.execute('PRAGMA foreign_key_check').fetchall()


def test_inline_offline_and_recovery_inventory():
    from scripts.audit_localization import INLINE_TABLES,report
    rows=report()['locales']
    for row in rows:
        for group in INLINE_TABLES:
            entry=row['groups'][group]
            assert entry['entries']>0 and not entry['errors'],(row['code'],group)
            assert entry['explicit_english_fallback']==(row['code'] not in {'en','fr','nl','de'})
            if entry['explicit_english_fallback']:
                assert entry['entries']==entry['equal_to_english']


def test_offline_editorial_pass():
    root=ROOT/'kidontrack/static/locales'
    for code in LANGUAGES:
        data=json.loads((root/f'{code}.json').read_text())
        assert OFFLINE_EDITORIAL_KEYS <= data.keys()
        for a,b in [('clear_local','reconnect'),('synced','sync_now'),('timer','start_timer')]:
            assert data[a]!=data[b],(code,a,b)
    assert json.loads((root/'et.json').read_text())['sync_now']=='Sünkrooni kohe'
    assert json.loads((root/'hu.json').read_text())['timer']=='Időzítő'
    assert json.loads((root/'es.json').read_text())['synced']=='Sincronizado'


def test_inline_literals_reject_executable_or_duplicate_entries():
    import ast
    import pytest
    from scripts.audit_localization import literal_string_map
    assert literal_string_map(ast.parse("{en:{message:'Hello'}}",mode='eval').body)=={'en':{'message':'Hello'}}
    for source in ["{en:fetch('x')}","{en:42}","{en:'a',en:'b'}","{en:{x:'a',x:'b'}}","{**other}"]:
        with pytest.raises(ValueError):
            literal_string_map(ast.parse(source,mode='eval').body)
