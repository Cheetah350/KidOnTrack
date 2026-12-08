"""Synthetic browser server fault injection, never imported by the product."""
from contextlib import contextmanager
import os
from pathlib import Path


class FaultControl:
    def __init__(self, root):
        self.root = Path(root)
        self.unavailable = self.root / 'me-unavailable'
        self.observed = self.root / 'me-observed'
        self.writes = self.root / 'routine-writes'

    @contextmanager
    def outage(self):
        if self.unavailable.exists():
            raise FileExistsError("Synthetic outage already active")
        self.observed.unlink(missing_ok=True)
        self.unavailable.touch(exist_ok=False)
        try:
            yield
        finally:
            self.unavailable.unlink(missing_ok=True)

    def write_count(self):
        if not self.writes.exists():
            return 0
        return int(self.writes.read_text(encoding='ascii'))

    def wrap(self, application):
        async def app(scope, receive, send):
            if scope.get('type') == 'http':
                route = (scope.get('method'), scope.get('path'))
                if route == ('GET', '/api/me') and self.unavailable.exists():
                    # Confirm the real request reached the server; no headers,
                    # query strings, tokens or request bodies are recorded.
                    self.observed.touch()
                    await send({'type': 'http.response.start', 'status': 503,
                                'headers': [(b'cache-control', b'no-store'),
                                            (b'content-type', b'application/json')]})
                    await send({'type': 'http.response.body', 'body': b'{"detail":"Synthetic outage"}'})
                    return
                if route == ('POST', '/api/routines'):
                    # Count attempts, including rejected writes. Only one
                    # synthetic server process may use this control directory.
                    count = self.write_count()
                    self.writes.write_text(str(count + 1), encoding='ascii')
            await application(scope, receive, send)
        return app


def create_app():
    root = Path(os.environ['KOT_BROWSER_FAULT_ROOT']).resolve(strict=True)
    if (os.environ.get('GITHUB_ACTIONS') != 'true' or os.environ.get('RUNNER_OS') != 'Linux'
            or os.environ.get('RUNNER_ENVIRONMENT') != 'github-hosted'
            or not root.is_relative_to(Path(os.environ['RUNNER_TEMP']).resolve(strict=True))
            or root != Path(os.environ['MYROUTINE_DATA']).resolve(strict=True)
            or os.environ.get('MYROUTINE_SECURE_COOKIE') != 'true'):
        raise RuntimeError('Disposable HTTPS browser fixture required')
    from kidontrack.app import app
    return FaultControl(root).wrap(app)
