import asyncio

import pytest

from tests.browser_fault import FaultControl


def request(app, method, path, *, kind='http'):
    messages = []

    async def receive():
        raise AssertionError('Fault fixture must not read the request body')

    async def send(message):
        messages.append(message)

    asyncio.run(app({'type': kind, 'method': method, 'path': path}, receive, send))
    return messages


async def upstream(scope, receive, send):
    await send({'type': 'fixture.upstream'})


def test_real_me_fault_and_recovery(tmp_path):
    control = FaultControl(tmp_path)
    app = control.wrap(upstream)
    assert request(app, 'GET', '/api/me') == [{'type': 'fixture.upstream'}]
    with control.outage():
        assert not control.observed.exists()
        messages = request(app, 'GET', '/api/me')
        assert control.observed.exists()
        assert messages[0]['status'] == 503
        assert (b'cache-control', b'no-store') in messages[0]['headers']
        assert messages[1]['type'] == 'http.response.body'
    assert request(app, 'GET', '/api/me') == [{'type': 'fixture.upstream'}]
    assert not control.unavailable.exists()


def test_fault_is_scoped_and_write_attempts_counted(tmp_path):
    control = FaultControl(tmp_path)
    app = control.wrap(upstream)
    with control.outage():
        for method, path in [('GET', '/api/routines'), ('POST', '/api/me'),
                             ('GET', '/api/me/other'), ('GET', '/api/health')]:
            assert request(app, method, path) == [{'type': 'fixture.upstream'}]
        assert request(app, 'GET', '/api/me', kind='lifespan') == [{'type': 'fixture.upstream'}]
        assert not control.observed.exists()
        assert control.write_count() == 0
        assert request(app, 'POST', '/api/routines') == [{'type': 'fixture.upstream'}]
        assert control.write_count() == 1
    request(app, 'POST', '/api/routines')
    assert control.write_count() == 2


def test_outage_cleared_on_failure_and_receipt_reset(tmp_path):
    control = FaultControl(tmp_path)
    control.observed.touch()
    with pytest.raises(RuntimeError, match='synthetic failure'):
        with control.outage():
            assert not control.observed.exists()
            raise RuntimeError('synthetic failure')
    assert not control.unavailable.exists()


def test_nested_outage_rejected(tmp_path):
    control = FaultControl(tmp_path)
    with control.outage():
        control.observed.touch()
        with pytest.raises(FileExistsError):
            with control.outage():
                pytest.fail('must not override active outage')
        assert control.unavailable.exists()
        assert control.observed.exists()
    assert not control.unavailable.exists()
