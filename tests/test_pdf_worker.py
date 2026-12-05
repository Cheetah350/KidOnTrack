"""Exercise the bounded parser in a real subprocess and preserve the import gate."""
import subprocess
import sys

import pytest
from fastapi import HTTPException

from kidontrack import family, pdf_extract
from windows.smoke_backend import synthetic_pdf
from test_app import clients


def worker(raw):
    return subprocess.run([sys.executable, '-m', 'kidontrack.pdf_extract'],
                          input=raw, capture_output=True, timeout=12)


def test_worker_utf8():
    result = worker(synthetic_pdf())
    assert result.returncode == 0, result.stderr
    assert result.stdout.decode('utf-8').strip() == 'École synthétique'


@pytest.mark.parametrize('raw', [b'not a PDF', synthetic_pdf(31), synthetic_pdf(encrypted=True), b'x' * 5_000_001], ids=['malformed', 'page-limit', 'encrypted', 'file-limit'])
def test_worker_rejects_invalid_or_unbounded_input(raw):
    assert worker(raw).returncode != 0


def test_import_lock_released_after_worker_error():
    with pytest.raises(subprocess.CalledProcessError):
        family.extract_text(b'not a PDF', 'pdf')
    assert family.extract_text(synthetic_pdf(), 'pdf').strip() == 'École synthétique'
    assert family.PDF_LOCK.acquire(blocking=False)
    try:
        with pytest.raises(HTTPException) as error:
            family.extract_text(synthetic_pdf(), 'pdf')
        assert error.value.status_code == 503
    finally:
        family.PDF_LOCK.release()


def test_worker_refuses_to_parse_if_limits_fail(monkeypatch):
    def fail():
        raise OSError('fixture: limits unavailable')

    monkeypatch.setattr(pdf_extract, 'apply_limits', fail)
    # The test runner's stdin cannot be read; failure must occur first.
    with pytest.raises(OSError, match='limits unavailable'):
        pdf_extract.main()


def test_frozen_windows_dispatch_before_profile(monkeypatch):
    from windows import server_backend

    monkeypatch.setattr(sys, 'argv', ['fixture.exe', 'pdf-extract'])
    monkeypatch.setattr(pdf_extract, 'main', lambda: 0)
    def no_profile():
        pytest.fail('PDF worker must not initialize a server profile')
    monkeypatch.setattr(server_backend, 'profile', no_profile)
    assert server_backend.main() == 0


def test_frozen_windows_uses_worker_action(monkeypatch):
    monkeypatch.setattr(sys, 'frozen', True, raising=False)
    monkeypatch.setattr(sys, 'platform', 'win32')
    calls = []

    def run(command, **options):
        calls.append((command, options))
        return subprocess.CompletedProcess(command, 0, stdout=b'fixture')

    monkeypatch.setattr(subprocess, 'run', run)
    assert family.extract_text(b'fixture', 'pdf') == 'fixture'
    command, options = calls[0]
    assert command == [sys.executable, 'pdf-extract']
    assert options['input'] == b'fixture' and options['timeout'] == 12 and options['check']


def test_authenticated_pdf_preview_and_recovery(clients):
    import base64
    from test_app import create_child, child

    uid = create_child(clients, 'PdfFixture')
    payload = {'child_id': uid, 'format': 'pdf', 'content': base64.b64encode(synthetic_pdf()).decode()}
    path = '/api/family/import/preview'
    response = clients.post(path, json=payload)
    assert response.status_code == 200 and response.json()['text'].strip() == 'École synthétique'
    assert response.json()['requires_review'] and response.json()['events'] == []
    assert child('PdfFixture').post(path, json=payload).status_code == 403
    assert clients.post(path, json={**payload, 'content': base64.b64encode(b'not a PDF').decode()}).status_code == 400
    assert clients.post(path, json=payload).status_code == 200
