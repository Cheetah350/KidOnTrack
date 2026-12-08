"""Manage only a disposable loopback test server, not browser offline emulation."""
import socket
import subprocess
from urllib.parse import urlsplit


# Bound Uvicorn's own shutdown before the controller's ten-second deadline.
# Only the disposable WebKit fixture uses these flags, not the product.
UVICORN_FIXTURE_ARGS = ('--workers', '1', '--timeout-keep-alive', '1',
                        '--timeout-graceful-shutdown', '2')


class LoopbackOrigin:
    def __init__(self, origin, launch):
        url = urlsplit(origin)
        if (url.scheme != 'https' or url.hostname != '127.0.0.1' or not url.port
                or url.username or url.password or url.path or url.query or url.fragment):
            raise ValueError('Expected an exact loopback HTTPS fixture origin')
        self.origin = origin
        self.port = url.port
        self.launch = launch
        self.process = None

    def assert_stopped(self):
        if self.process is not None:
            raise RuntimeError('Fixture process still assigned')
        # Do not interpret a timeout or an unexpected network error as proof.
        try:
            connection = socket.create_connection(('127.0.0.1', self.port), timeout=1)
        except ConnectionRefusedError:
            return
        connection.close()
        raise RuntimeError('Fixture origin still listening')

    def start(self):
        self.assert_stopped()
        self.process, actual = self.launch()
        if actual != self.origin or self.process.poll() is not None:
            self.stop()
            raise RuntimeError('Fixture failed to restore the same origin')

    def stop(self):
        if self.process is not None:
            process = self.process
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)
                    self.process = None
                    raise RuntimeError('Fixture did not stop gracefully')
            self.process = None
        self.assert_stopped()

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, *exc):
        self.stop()
