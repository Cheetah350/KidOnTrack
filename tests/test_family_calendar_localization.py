import json
from pathlib import Path


def test_family_calendar_and_progress_labels():
    root=Path(__file__).resolve().parents[1]/'kidontrack/static/locales'
    languages=[row['code'] for row in json.loads((root/'manifest.json').read_text())['languages']]
    assert len(languages)==34 and len(set(languages))==34
    keys=['Progression','Filtrer par enfant','Tous les enfants','conflicts','calendar_conflict',
          'family_simultaneous','family_overlay_limit','custody_copy','custody_copy_help','packing_batch_help',
          'home_id','all_homes','start_time','assigned','unassigned','conflict']
    for code in languages:
        labels=json.loads((root/(code+'.json')).read_text())
        assert all(isinstance(labels.get(key),str) and labels[key].strip() for key in keys),code
        if code!='en':
            assert labels['conflicts']!='Overlapping events',code


def test_structured_material_labels_and_beta_fallbacks():
    root=Path(__file__).resolve().parents[1]/'kidontrack/static/locales'
    languages=[row['code'] for row in json.loads((root/'manifest.json').read_text())['languages']]
    keys=['material_catalogue','structured_packing_models','material_category','material_quantity',
          'structured_packing_help','structured_packing_refresh','material_unavailable','material_restore','material_catalog_limit']
    english=json.loads((root/'en.json').read_text())
    for code in languages:
        labels=json.loads((root/(code+'.json')).read_text())
        assert all(isinstance(labels.get(key),str) and labels[key].strip() for key in keys),code
        if code not in {'en','fr','nl','de','es','it','pl','pt'}:
            assert all(labels[k]==english[k] for k in keys[4:]),code


def test_transfer_labels_and_beta_fallbacks():
    root=Path(__file__).resolve().parents[1]/'kidontrack/static/locales'
    languages=[row['code'] for row in json.loads((root/'manifest.json').read_text())['languages']]
    keys=['transfer_checklists','transfer_upcoming','transfer_online_only','transfer_review_help','transfer_stale']
    english=json.loads((root/'en.json').read_text())
    for code in languages:
        labels=json.loads((root/(code+'.json')).read_text())
        assert all(isinstance(labels.get(k),str) and labels[k].strip() for k in keys),code
        if code in {'cs','da','ro','sv'}:
            assert all(labels[k]!=english[k] for k in keys[2:]),code
        elif code in {'fi','no'}:
            assert all(labels[k]!=english[k] for k in ('transfer_review_help','transfer_stale')),code
            assert labels['transfer_online_only']==english['transfer_online_only'],code
        elif code not in {'en','fr','nl','de','es','it','pl','pt'}:
            assert all(labels[k]==english[k] for k in keys[2:]),code


def test_activity_checklist_labels_and_beta_fallbacks():
    root=Path(__file__).resolve().parents[1]/'kidontrack/static/locales'
    languages=[row['code'] for row in json.loads((root/'manifest.json').read_text())['languages']]
    keys=['event_checklists','event_checklists_upcoming','event_checklist_review','structured_packing_help','transfer_online_only','transfer_stale']
    english=json.loads((root/'en.json').read_text())
    for code in languages:
        labels=json.loads((root/(code+'.json')).read_text())
        assert all(isinstance(labels.get(k),str) and labels[k].strip() for k in keys),code
        if code in {'cs','da','ro','sv'}:
            assert all(labels[k]!=english[k] for k in ('event_checklist_review','transfer_online_only','transfer_stale')),code
            assert labels['structured_packing_help']==english['structured_packing_help'],code
        elif code in {'fi','no'}:
            assert all(labels[k]!=english[k] for k in ('event_checklist_review','transfer_stale')),code
            assert all(labels[k]==english[k] for k in ('structured_packing_help','transfer_online_only')),code
        elif code not in {'en','fr','nl','de','es','it','pl','pt'}:
            assert all(labels[k]==english[k] for k in keys[2:]),code


def test_checklist_history_reuses_active_locales():
    root=Path(__file__).resolve().parents[1]/'kidontrack/static/locales'
    languages=[row['code'] for row in json.loads((root/'manifest.json').read_text())['languages']]
    keys=['history_log','history_create','Historique','occ_cancelled','calendar_loading','Erreur']
    for code in languages:
        labels=json.loads((root/(code+'.json')).read_text())
        assert all(isinstance(labels.get(k),str) and labels[k].strip() for k in keys),code


def test_checklist_pagination_labels():
    root=Path(__file__).resolve().parents[1]/'kidontrack/static/locales'
    languages=[row['code'] for row in json.loads((root/'manifest.json').read_text())['languages']]
    for code in languages:
        labels=json.loads((root/(code+'.json')).read_text())
        assert all(isinstance(labels.get(k),str) and labels[k].strip() for k in ('checklist_first_page','checklist_next_page')),code

def test_new_family_features_and_translated_drafts():
    root=Path(__file__).resolve().parents[1]/'kidontrack/static/locales'
    languages=[row['code'] for row in json.loads((root/'manifest.json').read_text())['languages']]
    keys=['driver_id','pickup_id','transport_overlap','series_packing_rule','series_packing_help',
          'series_packing_reminder','series_packing_review_needed','packing_summary','packing_summary_help',
          'vacation_annual','vacation_annual_help','vacation_transfer_day']
    translated=['structured_packing_help','structured_packing_refresh','material_unavailable','material_restore',
                'transfer_online_only','transfer_review_help','transfer_stale','event_checklist_review','material_catalog_limit']
    english=json.loads((root/'en.json').read_text())
    for code in languages:
        labels=json.loads((root/(code+'.json')).read_text())
        assert all(isinstance(labels.get(k),str) and labels[k].strip() for k in keys),code
        if code in {'es','it','pl','pt'}:
            assert all(labels[k]!=english[k] for k in keys+translated),code
        if code not in {'en','fr','nl','de','es','it','pl','pt'}:
            assert all(labels[k]==english[k] for k in keys),code

def test_v20_policy_and_offline_labels():
    root=Path(__file__).resolve().parents[1]/'kidontrack/static/locales'
    languages=[row['code'] for row in json.loads((root/'manifest.json').read_text())['languages']]
    keys=['transfer_rule','transfer_rule_help','transfer_rule_reminder','vacation_save_policy',
          'vacation_policy_help','vacation_policies','structured_offline_limit','transfer_online_only']
    english=json.loads((root/'en.json').read_text())
    translated={'fr','nl','de','es','it','pl','pt','cs','da','ro','sv'}
    for code in languages:
        labels=json.loads((root/(code+'.json')).read_text())
        assert all(isinstance(labels.get(k),str) and labels[k].strip() for k in keys),code
        if code in translated:
            assert all(labels[k]!=english[k] for k in keys),code
        else:
            assert all(labels[k]==english[k] for k in keys),code

def test_v21_history_transport_and_usage_labels():
    root=Path(__file__).resolve().parents[1]/'kidontrack/static/locales'
    languages=[row['code'] for row in json.loads((root/'manifest.json').read_text())['languages']]
    keys=['driver_trip','pickup_trip','transport_shared','transport_shared_help','custody_history_context',
          'custody_history_help','custody_history_at','custody_history_time','custody_history_unknown','custody_history_baseline',
          'custody_history_limit','material_usage','material_usage_individual','material_usage_reusable','material_usage_shareable',
          'material_usage_mixed','material_usage_help','material_minimum']
    english=json.loads((root/'en.json').read_text())
    translated={'fr','nl','de','es','it','pl','pt','cs','da','sv'}
    for code in languages:
        labels=json.loads((root/(code+'.json')).read_text())
        assert all(isinstance(labels.get(k),str) and labels[k].strip() for k in keys),code
        if code in translated:
            assert any(labels[k]!=english[k] for k in keys),code
        else:
            assert all(labels[k]==english[k] for k in keys),code



def test_event_batch_labels_in_all_active_locales():
    root=Path(__file__).resolve().parents[1]/'kidontrack/static/locales'
    languages=[row['code'] for row in json.loads((root/'manifest.json').read_text())['languages']]
    keys=['batch_help','batch_duplicate','reminder_minutes','stage','manual_duplicate','all_homes','trip','camp']
    english=json.loads((root/'en.json').read_text())
    for code in languages:
        labels=json.loads((root/(code+'.json')).read_text())
        assert all(isinstance(labels.get(key),str) and labels[key].strip() for key in keys),code
        assert '20' in labels['batch_help'],code
        if code!='en':
            assert all(labels[k]!=english[k] for k in ('batch_help','batch_duplicate')),code


def test_group_stay_archive_labels_all_active_locales():
    root=Path(__file__).resolve().parents[1]/'kidontrack/static/locales'
    en=json.loads((root/'en.json').read_text())
    for row in json.loads((root/'manifest.json').read_text())['languages']:
        code=row['code'];d=json.loads((root/(code+'.json')).read_text())
        assert '2' in d['batch_archive_help'] and '20' in d['batch_archive_help'],code
        assert d['batch_archive_title'].strip(),code
        if code!='en':assert all(d[k]!=en[k] for k in ('batch_archive_title','batch_archive_help')),code
