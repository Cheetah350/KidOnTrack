import base64
import io
import json
import sqlite3
import sys
from datetime import date, datetime, timedelta, timezone

import http_ece
import pytest
import requests
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from kidontrack import cli, db, planner, reminders
from test_app import child, clients, create_child, items, make_task


def test_rejected_restore_preserves_live_database(clients, monkeypatch, tmp_path):
    uid = create_child(clients, 'Alex')
    task_id, _ = make_task(clients, [uid])
    rejected = tmp_path / 'incompatible.sqlite3'
    with sqlite3.connect(rejected) as connection:
        connection.execute('PRAGMA user_version=1')
        connection.execute('CREATE TABLE users(id INTEGER PRIMARY KEY)')
    monkeypatch.setattr(sys, 'argv', ['cli', 'restore', str(rejected)])
    with pytest.raises(SystemExit) as result:
        cli.main()
    assert result.value.code == 2
    assert clients.get('/api/me').status_code == 200
    assert items(clients)[0]['task_id'] == task_id


def test_cli_backup_does_not_upgrade_old_database(clients, monkeypatch, tmp_path):
    from pathlib import Path
    old = tmp_path / 'old.sqlite3'
    with sqlite3.connect(old) as connection:
        connection.executescript(Path(__file__).with_name('schema-v1.sql').read_text())
        connection.execute('PRAGMA user_version=1')
    monkeypatch.setattr(db, 'DB', old)
    backup = tmp_path / 'backup.sqlite3'
    monkeypatch.setattr(sys, 'argv', ['cli', 'backup', str(backup)])
    cli.main()
    for path in (old, backup):
        with sqlite3.connect(path) as connection:
            assert connection.execute('PRAGMA user_version').fetchone()[0] == 1
            assert connection.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'


def test_validation_response_omits_fields_and_disallows_unbounded_body(clients):
    password = 'synthetic-password-' * 20
    response = clients.post('/api/login', json={'username': 'admin', 'password': password})
    assert response.status_code == 422
    assert password not in response.text
    assert response.headers['cache-control'] == 'no-store'
    assert clients.post('/api/users', headers={'Transfer-Encoding': 'chunked'}).status_code == 411


def test_event_changes_refresh_materialized_tasks(clients):
    uid = create_child(clients, 'Alex')
    task_id, _ = make_task(clients, [uid])
    route = '/api/planner/series'
    event = {'child_id': uid, 'title': 'Training', 'repeat': {'start': db.today()},
             'start_time': '18:30', 'end_time': '19:30', 'end_day_offset': 0, 'travel': 20}
    event_id = clients.post(route, json=event).json()['id']
    response = clients.put(f'/api/family/task-options/{task_id}',
                           json={'event_id': event_id, 'anchor': 'departure'})
    assert response.status_code == 200
    first = items(clients)[0]
    assert first['due_time'] == '18:10'
    assert clients.put(f'{route}/{event_id}', json={**event, 'start_time': '19:00'}).status_code == 200
    edited = items(clients)[0]
    assert edited['id'] == first['id'] and edited['due_time'] == '18:40'
    assert clients.delete(f'{route}/{event_id}').status_code == 200
    assert not items(clients)


def test_completed_checklist_stays_frozen(clients):
    uid = create_child(clients, 'Alex')
    alex = child('Alex')
    task_id, _ = make_task(clients, [uid])
    occurrence_id = items(alex)[0]['id']
    task = f'/api/family/task-options/{task_id}'
    steps = f'/api/family/steps/{occurrence_id}'
    assert clients.put(task, json={'steps': ['Pencil', 'Notebook']}).status_code == 200
    for step in ('Pencil', 'Notebook'):
        assert alex.put(steps, json={'step': step, 'done': True}).status_code == 200
    assert alex.put(f'/api/occurrences/{occurrence_id}', json={'completed': True}).status_code == 200
    assert clients.put(task, json={'steps': ['Laptop']}).status_code == 200
    assert alex.get(steps).json() == [{'step': step, 'done': True} for step in ('Pencil', 'Notebook')]


def test_school_profiles_share_refreshed_cache(clients, monkeypatch):
    calls = []
    data = [{'id': 'fixture-holiday', 'startDate': '2026-12-21', 'endDate': '2027-01-03',
             'name': [{'language': 'EN', 'text': 'Winter break'}]}]

    def fetch(path, params):
        calls.append((path, params))
        return data

    monkeypatch.setattr(planner, 'fetch_holidays', fetch)
    profile_ids = []
    for name in ('Alex', 'Casey'):
        uid = create_child(clients, name)
        response = clients.put('/api/family/school-profile', json={
            'child_id': uid, 'country': 'BE', 'group': 'BE-FR',
            'first': '2026-12-01', 'last': '2027-01-31',
        })
        profile_ids.append(response.json()['id'])

    def sync(profile_id):
        response = clients.post(f'/api/family/school-profile/{profile_id}/sync')
        assert response.status_code == 200 and response.json()['error'] is None

    sync(profile_ids[0])
    with db.tx(True) as connection:
        connection.execute("UPDATE holiday_cache SET fetched_at='2000-01-01T00:00:00+00:00'")
    sync(profile_ids[0])
    sync(profile_ids[1])
    assert len(calls) == 2
    assert calls[0][1] == {
        'countryIsoCode': 'BE', 'groupCode': 'BE-FR', 'languageIsoCode': 'EN',
        'validFrom': '2026-12-01', 'validTo': '2027-01-31',
    }


def test_real_web_push_encoding_with_local_transport(monkeypatch):
    receiver = ec.generate_private_key(ec.SECP256R1())
    public_key = receiver.public_key().public_bytes(serialization.Encoding.X962,
                                                    serialization.PublicFormat.UncompressedPoint)
    auth_secret = b'test-auth-secret'
    payload = {'title': 'KidOnTrack', 'body': reminders.TEXT['nl'], 'job': 42}
    subscription = {
        'endpoint': 'https://fcm.googleapis.com/fcm/send/synthetic',
        'keys': {'p256dh': reminders.b64(public_key), 'auth': reminders.b64(auth_secret)},
    }

    def send(session, request, **kwargs):
        assert request.url == subscription['endpoint']
        assert kwargs['allow_redirects'] is False
        assert session.trust_env is False
        assert request.headers['Content-Encoding'] == 'aes128gcm'
        assert request.headers['Authorization'].startswith('vapid ')
        encoded = request.body
        decoded = http_ece.decrypt(encoded, private_key=receiver, auth_secret=auth_secret,
                                   version='aes128gcm')
        assert json.loads(decoded) == payload
        response = requests.Response()
        response.status_code = 201
        return response

    monkeypatch.setattr(requests.Session, 'send', send)
    monkeypatch.setenv('KOT_VAPID_SUBJECT', 'mailto:synthetic@example.test')
    vapid_key = ec.generate_private_key(ec.SECP256R1())
    assert reminders.deliver({'endpoint': subscription['endpoint'], 'data': json.dumps(subscription)},
                             vapid_key, payload) == 201


def test_revoking_session_clears_push_subscription(clients):
    create_child(clients, 'Alex')
    alex = child('Alex')
    receiver = ec.generate_private_key(ec.SECP256R1())
    public_key = receiver.public_key().public_bytes(serialization.Encoding.X962,
                                                    serialization.PublicFormat.UncompressedPoint)
    response = alex.put('/api/reminders/subscription', json={
        'endpoint': 'https://fcm.googleapis.com/fcm/send/revocation',
        'keys': {'p256dh': reminders.b64(public_key), 'auth': reminders.b64(b'test-auth-secret')},
        'quiet_start': '21:00', 'quiet_end': '07:00',
    })
    assert response.status_code == 200, response.text
    assert alex.get('/api/reminders/subscription').json()['quiet_start'] == '21:00:00'
    assert alex.post('/api/reminders/test').status_code == 200
    assert alex.post('/api/logout').status_code == 200
    with db.tx() as connection:
        assert connection.execute('SELECT count(*) FROM push_subscriptions').fetchone()[0] == 0
        assert connection.execute('SELECT count(*) FROM push_jobs').fetchone()[0] == 0


def test_bounded_pdf_text_import(clients):
    uid = create_child(clients, 'Alex')
    writer = PdfWriter()
    page = writer.add_blank_page(612, 792)
    font = DictionaryObject({
        NameObject('/Type'): NameObject('/Font'), NameObject('/Subtype'): NameObject('/Type1'),
        NameObject('/BaseFont'): NameObject('/Helvetica'),
    })
    page[NameObject('/Resources')] = DictionaryObject({
        NameObject('/Font'): DictionaryObject({NameObject('/F1'): writer._add_object(font)}),
    })
    contents = DecodedStreamObject()
    contents.set_data(b'BT /F1 20 Tf 50 700 Td (Synthetic school timetable) Tj ET')
    page[NameObject('/Contents')] = writer._add_object(contents)
    pdf = io.BytesIO()
    writer.write(pdf)
    response = clients.post('/api/family/import/preview', json={
        'child_id': uid, 'format': 'pdf', 'content': base64.b64encode(pdf.getvalue()).decode(),
    })
    assert response.status_code == 200, response.text
    assert 'Synthetic school timetable' in response.json()['text']
    assert response.json()['requires_review']
    assert response.json()['events'] == []


def test_scoped_parent_event_edits_are_explicit_and_local(clients):
    from fastapi.testclient import TestClient
    from kidontrack.app import app

    uid = create_child(clients, 'Alex')
    home = clients.post('/api/planner/homes', json={'child_id': uid, 'name': 'Home A'}).json()['id']
    other = clients.post('/api/planner/homes', json={'child_id': uid, 'name': 'Home B'}).json()['id']
    grant = {'child_id': uid, 'home_id': home}
    response = clients.post('/api/family/coparents', json={
        'username': 'co-parent', 'name': 'Sam', 'password': 'synthetic-parent-pass', 'grants': [grant],
    })
    coparent_id = response.json()['id']
    route = '/api/family/shared-events'
    grants_route = f'/api/family/coparents/{coparent_id}/grants'
    event = {'child_id': uid, 'home_id': home, 'title': 'Training', 'repeat': {'start': db.today()}}
    common = clients.post('/api/planner/series', json={**event, 'home_id': None}).json()['id']
    with TestClient(app, headers={'X-KidOnTrack': '1'}) as co_parent:
        assert co_parent.post('/api/login', json={
            'username': 'co-parent', 'password': 'synthetic-parent-pass',
        }).status_code == 200
        assert co_parent.post(route, json=event).status_code == 403
        assert clients.put(grants_route, json={'grants': [{**grant, 'can_edit': True}]}).status_code == 200
        assert co_parent.post(route, json={**event, 'home_id': other}).status_code == 403
        saved = co_parent.post(route, json=event)
        assert saved.status_code == 200, saved.text
        event_id = saved.json()['id']
        assert co_parent.put(f'{route}/{common}', json=event).status_code == 404
        assert co_parent.put(f'{route}/{event_id}', json={**event, 'title': 'Art class'}).status_code == 200
        listings = co_parent.get(route, params=grant)
        assert [item['title'] for item in listings.json()] == ['Art class']
        assert co_parent.delete(f'{route}/{event_id}', params=grant).status_code == 200
        assert clients.put(grants_route, json={'grants': [grant]}).status_code == 200
        assert co_parent.get(route, params=grant).status_code == 403


def test_preparation_and_departure_respect_separate_custody_anchors(clients):
    uid = create_child(clients, 'Alex')
    first = clients.post('/api/planner/homes', json={'child_id': uid, 'name': 'Home A'}).json()['id']
    second = clients.post('/api/planner/homes', json={'child_id': uid, 'name': 'Home B'}).json()['id']
    day = db.today()
    repeat = {'start': day}
    for home, start, end in [(first, '08:00', '18:00'), (second, '18:00', '23:00')]:
        assert clients.post('/api/planner/custody', json={
            'child_id': uid, 'home_id': home, 'repeat': repeat,
            'start_time': start, 'end_time': end, 'end_day_offset': 0,
        }).status_code == 200
    event = clients.post('/api/planner/series', json={
        'child_id': uid, 'title': 'Football', 'repeat': repeat, 'start_time': '18:30',
        'end_time': '19:30', 'end_day_offset': 0, 'travel': 20, 'preparation': 20,
    }).json()['id']
    response = clients.put(f'/api/family/event-options/{event}', json={
        'travel_by_home': {first: 50, second: 15},
        'preparation_by_home': {first: 25, second: 5},
    })
    assert response.status_code == 200, response.text
    result = clients.get('/api/planner/agenda', params={'child_id': uid, 'first': day, 'last': day})
    outcome, = result.json()['events']
    assert outcome['context']['home_id'] == first
    assert outcome['departure_context']['home_id'] == second
    assert datetime.fromisoformat(outcome['preparation']).astimezone(db.TZ).strftime('%H:%M') == '17:50'
    assert datetime.fromisoformat(outcome['departure']).astimezone(db.TZ).strftime('%H:%M') == '18:15'


def test_rolling_school_profile_rolls_at_configured_school_year(clients, monkeypatch):
    uid = create_child(clients, 'Alex')
    monkeypatch.setattr(db, 'today', lambda: '2027-09-01')
    provider = [{'id': 'fall', 'startDate': '2027-10-25', 'endDate': '2027-10-31',
                 'name': [{'language': 'EN', 'text': 'Fall break'}]}]
    observed = []

    def fetch(path, params):
        observed.append((params['validFrom'], params['validTo']))
        return provider

    monkeypatch.setattr(planner, 'fetch_holidays', fetch)
    response = clients.put('/api/family/school-profile', json={
        'child_id': uid, 'country': 'BE', 'group': 'BE-FR', 'rolling': True,
        'first': '2026-09-01', 'last': '2027-08-31',
    })
    profile_id = response.json()['id']
    status = clients.post(f'/api/family/school-profile/{profile_id}/sync')
    assert status.json()['error'] is None, status.text
    assert observed == [('2027-09-01', '2029-08-31')]
    stored, = clients.get('/api/family/school-profiles', params={'child_id': uid}).json()
    assert stored['window'] == {'first': '2027-09-01', 'last': '2029-08-31'}


def test_xlsx_numeric_school_date_and_times(clients):
    import zipfile
    uid = create_child(clients, 'Alex')
    target = date(2026, 12, 1)
    serial = (target - date(1899, 12, 30)).days
    content = io.BytesIO()
    with zipfile.ZipFile(content, 'w') as archive:
        archive.writestr('xl/worksheets/sheet1.xml', f'''
            <worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>
            <row>
                <c r="A1" t="inlineStr"><is><t>title</t></is></c>
                <c r="B1" t="inlineStr"><is><t>date</t></is></c>
                <c r="C1" t="inlineStr"><is><t>start</t></is></c>
                <c r="D1" t="inlineStr"><is><t>end</t></is></c>
            </row><row>
                <c r="A2" t="inlineStr"><is><t>Algebra</t></is></c>
                <c r="B2"><v>{serial}</v></c>
                <c r="C2"><v>0.3333333333333333</v></c>
                <c r="D2"><v>0.375</v></c>
            </row></sheetData></worksheet>''')
    response = clients.post('/api/family/import/preview', json={
        'child_id': uid, 'format': 'xlsx', 'content': base64.b64encode(content.getvalue()).decode(),
    })
    assert response.status_code == 200, response.text
    item, = response.json()['events']
    assert item['repeat']['start'] == target.isoformat()
    assert (item['start_time'], item['end_time']) == ('08:00:00', '09:00:00')


def test_custody_preview_reports_conflict_without_activating_rule(clients):
    uid = create_child(clients, 'Alex')
    home = clients.post('/api/planner/homes', json={'child_id': uid, 'name': 'Home A'}).json()['id']
    other = clients.post('/api/planner/homes', json={'child_id': uid, 'name': 'Home B'}).json()['id']
    rule = {'child_id': uid, 'home_id': home, 'repeat': {'start': db.today()},
            'start_time': '09:00', 'end_time': '13:00', 'end_day_offset': 0}
    assert clients.post('/api/planner/custody', json=rule).status_code == 200
    draft = {**rule, 'home_id': other, 'start_time': '11:00', 'end_time': '15:00'}
    response = clients.post('/api/planner/custody/preview', json=draft)
    assert response.status_code == 200, response.text
    assert {row['status'] for row in response.json()} == {'assigned', 'conflict', 'unassigned'}
    rules = clients.get('/api/planner/custody', params={'child_id': uid}).json()
    assert len(rules) == 1
    assert rules[0]['home_id'] == home


def test_day_stay_replaces_only_the_routine_during_its_hours(clients):
    uid = create_child(clients, 'Alex')
    make_task(clients, [uid], title='Morning', due_time='08:00')
    make_task(clients, [uid], title='Ordinary noon', due_time='12:00')
    make_task(clients, [uid], title='Evening', due_time='20:00')
    replacement, _ = make_task(clients, [uid], title='Stage equipment', due_time='12:00')
    day = db.today()
    event_id = clients.post('/api/planner/series', json={
        'child_id': uid, 'title': 'Day camp', 'kind': 'stage', 'repeat': {'start': day},
        'start_time': '09:00', 'end_time': '16:00', 'end_day_offset': 0,
    }).json()['id']
    assert clients.put(f'/api/family/event-options/{event_id}', json={'routine': 'replace'}).status_code == 200
    assert clients.put(f'/api/family/task-options/{replacement}', json={'stay_event_id': event_id}).status_code == 200
    assert {item['title'] for item in items(clients)} == {'Morning', 'Stage equipment', 'Evening'}
    assert clients.delete(f'/api/planner/series/{event_id}').status_code == 200
    assert {item['title'] for item in items(clients)} == {'Morning', 'Ordinary noon', 'Evening'}
