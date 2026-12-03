"""Isolated API/SQLite contracts for the reusable packing draft library."""
from contextlib import contextmanager
import sqlite3

from fastapi import FastAPI, Header, HTTPException
from fastapi.testclient import TestClient
import pytest

from kidontrack.packing_templates import MAX_TEMPLATES, migrate, router


@pytest.fixture
def api(tmp_path):
    path = tmp_path / 'fixture.sqlite'

    @contextmanager
    def tx(write=False):
        with sqlite3.connect(path) as c:
            if write:
                c.execute('BEGIN IMMEDIATE')
            yield c

    with tx(True) as c:
        c.execute('CREATE TABLE events(id INTEGER PRIMARY KEY, material TEXT)')
        c.execute("INSERT INTO events VALUES(1,'Pencil')")
        c.execute('CREATE TABLE packing_checks(item TEXT PRIMARY KEY, checked INTEGER)')
        c.execute("INSERT INTO packing_checks VALUES('Pencil',1)")
        migrate(c)
        migrate(c)

    def parent(x_role: str = Header('none')):
        if x_role != 'parent':
            raise HTTPException(403)

    app = FastAPI()
    app.include_router(router(parent, tx))
    return TestClient(app, headers={'X-Role': 'parent'}), tx


PATH = '/packing-templates'
DRAFT = {'name': 'Camp', 'items': ['Bottle', 'Shoes']}


def test_create_edit_delete_preserves_event_and_checks(api):
    client, tx = api
    row = client.post(PATH, json=DRAFT).json()
    assert row == {'id': 1, **DRAFT, 'revision': 1}
    assert client.get(PATH).json() == [row]
    path = f'{PATH}/{row["id"]}'
    edited = client.put(path, json={**DRAFT, 'items': ['Coat'], 'revision': 1}).json()
    assert edited['revision'] == 2 and edited['items'] == ['Coat']
    assert client.put(path, json={**DRAFT, 'revision': 1}).status_code == 409
    assert client.delete(path, params={'revision': 1}).status_code == 409
    assert client.delete(path, params={'revision': 2}).json() == {'ok': True}
    assert client.get(PATH).json() == []
    assert client.post(PATH, json=DRAFT).json()['id'] != row['id']
    with tx() as c:
        assert c.execute('SELECT material FROM events').fetchone()[0] == 'Pencil'
        assert c.execute('SELECT checked FROM packing_checks').fetchone()[0] == 1


@pytest.mark.parametrize('role', ['none', 'child', 'scoped'])
def test_every_method_requires_admin(api, role):
    client, _ = api
    headers = {'X-Role': role}
    assert client.get(PATH, headers=headers).status_code == 403
    assert client.post(PATH, json=DRAFT, headers=headers).status_code == 403
    assert client.put(PATH + '/1', json={**DRAFT, 'revision': 1}, headers=headers).status_code == 403
    assert client.delete(PATH + '/1', params={'revision': 1}, headers=headers).status_code == 403


@pytest.mark.parametrize('items', [[], [' '], ['a', ' a '], ['a,b'], ['a\nb'], ['x'*101], ['x']*81,
                                   [str(i)+'😀'*70 for i in range(20)]])
def test_invalid_equipment_drafts(api, items):
    client, _ = api
    assert client.post(PATH, json={'name': 'Test', 'items': items}).status_code == 422
    assert client.get(PATH).json() == []


def test_limit_and_trim(api):
    client, tx = api
    assert client.post(PATH, json={'name': '   ', 'items': ['A']}).status_code == 422
    assert client.post(PATH, json={**DRAFT, 'extra': True}).status_code == 422
    row = client.post(PATH, json={'name': ' Camp ', 'items': [' Bottle ']}).json()
    assert row['name'] == 'Camp' and row['items'] == ['Bottle']
    with tx(True) as c:
        c.executemany('INSERT INTO packing_templates(name,items) VALUES(?,?)',
                      [(str(i), '["A"]') for i in range(MAX_TEMPLATES - 1)])
    assert client.post(PATH, json=DRAFT).status_code == 409
    assert len(client.get(PATH).json()) == MAX_TEMPLATES
