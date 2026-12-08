import socket
import subprocess
import sys
import time

import pytest

from tests.browser_origin import LoopbackOrigin


def fixture():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    origin = f'https://127.0.0.1:{port}'
    processes = []

    def launch():
        # A real TCP listener, not a TLS/browser qualification.
        process = subprocess.Popen([sys.executable, '-m', 'http.server', str(port),
                                    '--bind', '127.0.0.1'], stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL)
        processes.append(process)
        deadline = time.monotonic() + 5
        try:
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    raise RuntimeError('Fixture terminated early')
                try:
                    with socket.create_connection(('127.0.0.1', port), timeout=.2):
                        return process, origin
                except ConnectionRefusedError:
                    time.sleep(.02)
            raise RuntimeError('Fixture did not bind')
        except BaseException:
            process.kill()
            process.wait(timeout=5)
            raise

    return origin, launch, processes


def test_real_listener_stops_and_restarts_at_same_origin():
    url, launch, processes = fixture()
    with LoopbackOrigin(url, launch) as control:
        with pytest.raises(RuntimeError, match='still assigned'):
            control.start()
        control.stop()
        control.assert_stopped()
        assert processes[0].poll() is not None
        control.start()
        assert len(processes) == 2 and processes[1].poll() is None
    assert all(process.poll() is not None for process in processes)
    control.assert_stopped()


def test_different_origin_fails_closed():
    url, launch, processes = fixture()

    def wrong():
        process, _ = launch()
        return process, 'https://127.0.0.1:1'

    control = LoopbackOrigin(url, wrong)
    with pytest.raises(RuntimeError, match='same origin'):
        control.start()
    assert processes[0].poll() is not None
    control.assert_stopped()


def test_occupied_origin_is_not_treated_as_offline():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        sock.listen()
        control = LoopbackOrigin(f'https://127.0.0.1:{sock.getsockname()[1]}',
                                 lambda: pytest.fail('must not launch'))
        with pytest.raises(RuntimeError, match='still listening'):
            control.start()


@pytest.mark.parametrize('url', ['http://127.0.0.1:4444', 'https://example.test:4444',
                                 'https://127.0.0.1:4444/path', 'https://127.0.0.1'])
def test_invalid_origin_rejected(url):
    with pytest.raises(ValueError, match='exact loopback'):
        LoopbackOrigin(url, lambda: pytest.fail('must not launch'))
