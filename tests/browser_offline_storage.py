"""Real IndexedDB with an isolated, synthetic app origin and no HTTP server."""
import os
from pathlib import Path

from playwright.sync_api import sync_playwright


STATIC = Path(__file__).resolve().parents[1] / 'kidontrack' / 'static'


def main():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv('CHROMIUM', '/usr/bin/chromium'))
        try:
            context = browser.new_context()
            page = context.new_page()
            page.clock.set_fixed_time('2026-12-15T12:00:00Z')
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            context.route('https://kot.test/**', lambda route: route.fulfill(
                content_type='text/html', body='<main></main>'))
            page.goto('https://kot.test/')
            page.add_script_tag(path=str(STATIC / 'offline-window.js'))
            page.evaluate("""async () => {
                await OfflineWindow.load();
                window.openFixture = () => new Promise((resolve,reject) => {
                    const req = indexedDB.open('kot-offline-window-v1',1);
                    req.onsuccess = () => resolve(req.result);
                    req.onerror = () => reject(req.error);
                });
                window.seed = async () => {
                    const db = await openFixture();
                    const today = new Date().toISOString().slice(0,10);
                    const tx = db.transaction('state', 'readwrite');
                    tx.objectStore('state').put({
                        generation: OfflineWindow.captureGeneration(),
                        local_revision: 1, user: {id: 1,role: 'child'}, paired: true,
                        window: {
                            protocol: 1,user_id: 1,role: 'child',tasks: [],timezone: 'UTC',
                            first: today,last: today,issued_at: new Date().toISOString(),
                            expires_at: new Date(Date.now()+3600000).toISOString(),
                            events: [{id: 5,day: today,title: 'Trip',readiness: [
                                {anchor: 'preparation',grant: 'fixture',day: today}
                            ]}]
                        },
                        queue: [{id: 'pending',title: 'Bag'}],conflicts: []
                    }, 'current');
                    await new Promise((resolve,reject) => {
                        tx.oncomplete = resolve;
                        tx.onabort = () => reject(tx.error);
                    });
                    db.close();
                    await OfflineWindow.load();
                };
                window.countRecords = async () => {
                    const db = await openFixture();
                    const count = db.transaction('state').objectStore('state').count('current');
                    db.close();
                    return new Promise((resolve,reject) => {
                        count.onsuccess = () => resolve(count.result);
                        count.onerror = () => reject(count.error);
                    });
                };
            }""")
            for revoked in (False, True):
                page.evaluate('seed()')
                assert page.evaluate('OfflineWindow.get().queue[0].id') == 'pending'
                if revoked:
                    # Both handlers read the same initial checkbox state. Actual
                    # readwrite transactions must preserve one immutable ID.
                    assert page.evaluate('''async () => {
                        const event = OfflineWindow.get().window.events[0];
                        const tap = () => OfflineWindow.confirmReady(event,event.readiness[0],null);
                        await Promise.all([tap(),tap()]);
                        await OfflineWindow.load();
                        return OfflineWindow.get().queue.map(row=>row.ready_anchor||row.id);
                    }''') == ['pending', 'preparation']
                    page.evaluate('OfflineWindow.lockSession()')
                    assert page.evaluate('OfflineWindow.get()') is None
                    assert page.evaluate('countRecords()') == 1
                page.evaluate('OfflineWindow.clear()')
                assert page.evaluate('countRecords()') == 0
            # A second page or a browser storage cleanup may request deletion.
            # An open connection should not block it or poison later transactions.
            page.evaluate('seed()')
            page.evaluate("""() => {
                window.offlineMode = true;
                window.resetSession = preserve => {
                    window.preserved = preserve;
                    window.offlineMode = false;
                };
                window.loginView = () => { window.signedOut = true; };
            }""")
            assert page.evaluate("""() => new Promise(resolve => {
                const req = indexedDB.deleteDatabase('kot-offline-window-v1');
                req.onsuccess = () => resolve('deleted');
                req.onblocked = () => resolve('blocked');
                req.onerror = () => resolve('failed');
            })""") == 'deleted'
            assert page.evaluate('window.signedOut && window.preserved && !OfflineWindow.get()')
            page.evaluate('OfflineWindow.load()')
            page.evaluate('seed()')
            assert page.evaluate('OfflineWindow.get().queue[0].id') == 'pending'
            # localStorage.clear() emits a storage event with a null key.
            other = context.new_page()
            other.goto('https://kot.test/')
            with page.expect_event('load', timeout=5000):
                other.evaluate('localStorage.clear()')
            assert page.evaluate('typeof OfflineWindow') == 'undefined'
            assert not errors, errors
            print('Chromium IndexedDB concurrent intents, clear, revoked retention and reopen PASS')
        finally:
            browser.close()


if __name__ == '__main__':
    main()
