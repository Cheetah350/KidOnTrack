"""Real Chromium lifecycle against a synthetic loopback shell, not native acceptance."""
import hashlib
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import tempfile
from threading import Thread

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
WORKER = (ROOT / 'kidontrack/static/sw.js').read_bytes()


def bundle(label):
    files = {'/': f'<!doctype html><title>{label}</title><script src="/static/app.js?v={label}"></script><h1>{label}</h1>'.encode(),
             f'/static/app.js?v={label}': f'window.shellLabel={json.dumps(label)};'.encode()}
    content = {'protocol': 1, 'assets': [{'url': path, 'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()}
              for path, data in files.items()], 'worker_sha256': hashlib.sha256(WORKER).hexdigest()}
    manifest = {**content, 'bundle_id': hashlib.sha256(json.dumps(content, sort_keys=True, separators=(',', ':')).encode()).hexdigest()}
    return files, manifest


class Server:
    def __init__(self):
        self.current = bundle('alpha')
        self.online = True
        self.corrupt = False
        state = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_GET(self):
                files, manifest = state.current
                if not state.online:
                    self.send_error(503)
                    return
                if self.path == '/web-bundle.json':
                    data, kind = json.dumps(manifest).encode(), 'application/json'
                elif self.path == '/sw.js':
                    data = ('const BUNDLE_ID='+json.dumps(manifest['bundle_id'])+';\n').encode()+WORKER
                    kind = 'application/javascript'
                elif self.path in files:
                    data = files[self.path]
                    kind = 'text/html' if self.path == '/' else 'application/javascript'
                    if state.corrupt and self.path != '/':
                        data = b'tampered'
                else:
                    self.send_error(404)
                    return
                self.send_response(200)
                self.send_header('Content-Type', kind)
                self.send_header('Cache-Control', 'no-store')
                self.send_header('Content-Length', str(len(data)))
                self.end_headers()
                try:
                    self.wfile.write(data)
                except BrokenPipeError:
                    pass

        self.http = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.url = f'http://127.0.0.1:{self.http.server_port}/'
        self.thread = Thread(target=self.http.serve_forever, daemon=True)
        self.thread.start()

    def close(self):
        self.http.shutdown(); self.http.server_close(); self.thread.join()


QUEUE = """async (write) => {
    const request = indexedDB.open('synthetic-queue',1);
    request.onupgradeneeded=()=>request.result.createObjectStore('ops');
    const db=await new Promise((ok,fail)=>{request.onsuccess=()=>ok(request.result);request.onerror=fail});
    const tx=db.transaction('ops',write?'readwrite':'readonly');
    const store=tx.objectStore('ops');
    const op=write?store.put('pending-fixture','id'):store.get('id');
    const result=await new Promise((ok,fail)=>{op.onsuccess=()=>ok(op.result);op.onerror=fail});
    await new Promise((ok,fail)=>{tx.oncomplete=ok;tx.onerror=fail;tx.onabort=fail});
    db.close();return result;
}"""


def run():
    server = Server()
    name = 'kidontrack-shell-'+server.current[1]['bundle_id']
    try:
        with tempfile.TemporaryDirectory() as profile, sync_playwright() as pw:
            def launch(offline=False):
                context = pw.chromium.launch_persistent_context(profile, executable_path=os.environ.get('CHROMIUM','/usr/bin/chromium'),
                    headless=True, args=['--no-sandbox', '--disable-background-networking'])
                context.set_offline(offline)
                page = context.pages[0]
                return context, page

            context, page = launch()
            try:
                assert page.goto(server.url).status == 200
                page.evaluate("navigator.serviceWorker.register('/sw.js')")
                page.wait_for_function('navigator.serviceWorker.controller !== null')
                page.evaluate(QUEUE, True)
                page.evaluate("localStorage.setItem('synthetic','keep')")
                assert page.evaluate('window.shellLabel') == 'alpha'
                assert page.evaluate('name=>caches.has(name)', name)
            finally:
                context.close()
            server.online = False
            context, page = launch(True)
            try:
                assert page.goto(server.url).status == 200
                assert page.evaluate('window.shellLabel') == 'alpha'
                assert page.evaluate(QUEUE, False) == 'pending-fixture'
                assert page.evaluate("localStorage.getItem('synthetic')") == 'keep'
                assert page.evaluate("async name=>(await caches.open(name)).delete('/__kot-shell-selection')", name)
            finally:
                context.close()
            # Worker process and persistent profile reopen with a missing marker.
            context, page = launch(True)
            try:
                assert page.goto(server.url).status == 200
                assert page.evaluate('window.shellLabel') == 'alpha'
                assert page.evaluate("async name=>await (await (await caches.open(name)).match('/__kot-shell-selection')).text()", name) == name
                assert page.evaluate(QUEUE, False) == 'pending-fixture'
                page.evaluate("async name=>{await (await caches.open(name)).put('/static/app.js?v=alpha',new Response('bad'))}", name)
                assert page.evaluate("async()=> (await fetch('/static/app.js?v=alpha')).status") == 503
                context.set_offline(False); server.online = True
                assert page.evaluate("async()=> (await fetch('/static/app.js?v=alpha')).text()") == 'window.shellLabel="alpha";'
                assert page.evaluate("async name=>await caches.delete(name)", name)
            finally:
                context.close()
            server.online = False
            context, page = launch(True)
            try:
                assert page.goto(server.url).status == 503
                assert page.evaluate(QUEUE, False) == 'pending-fixture'
                assert page.evaluate("localStorage.getItem('synthetic')") == 'keep'
                assert not page.evaluate('name=>caches.has(name)', name)
            finally:
                context.close()
            server.online = True
            context, page = launch()
            try:
                assert page.goto(server.url).status == 200
                assert page.evaluate('window.shellLabel') == 'alpha'
                assert page.evaluate(QUEUE, False) == 'pending-fixture'
                assert page.evaluate("localStorage.getItem('synthetic')") == 'keep'
            finally:
                context.close()
        print('Chromium persistent-profile shell lifecycle: PASS')
    finally:
        server.close()


if __name__ == '__main__':
    run()
