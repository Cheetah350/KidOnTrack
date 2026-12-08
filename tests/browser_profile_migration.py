"""Exercise the iOS migration storage script with real Chromium IndexedDB."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import Error, sync_playwright

SOURCE = Path(__file__).resolve().parents[1] / 'mobile/ios/App/NativeProfileMigration.swift'


def main():
    script = SOURCE.read_text().split('static let storageScript = #"""\n')[1].split('\n"""#')[0]
    marker = {'kot-offline-generation': 'generation-1'}
    op = {'id': 'pending-1', 'grant': 'synthetic'}
    state = {'generation': 'generation-1', 'local_revision': 2, 'user': {'id': 3, 'role': 'child'},
             'paired': True, 'window': {'protocol': 1, 'user_id': 3}, 'queue': [op], 'conflicts': []}
    raw = json.dumps({'local': marker, 'state': state}, separators=(',', ':'))
    with TemporaryDirectory() as directory, sync_playwright() as pw:
        def launch():
            ctx = pw.chromium.launch_persistent_context(directory, executable_path=os.getenv('CHROMIUM', '/usr/bin/chromium'))
            ctx.route('**/*', lambda route: route.fulfill(content_type='text/html', body='<!doctype html>'))
            return ctx

        def document(ctx, name):
            page = ctx.new_page()
            page.goto('https://' + name + '.invalid/')
            page.evaluate('() => {' + script + '\nwindow.migration={snapshot,restore};}')
            return page

        ctx = launch()
        source = document(ctx, 'legacy')
        source.evaluate('raw => migration.restore(raw)', raw)
        assert source.evaluate('() => migration.snapshot()') == raw
        # Stop the browser between the generation write and the IDB transaction.
        dest = document(ctx, 'signed')
        dest.evaluate('marker => localStorage.setItem("kot-offline-generation",marker)', state['generation'])
        ctx.close()

        ctx = launch()
        dest = document(ctx, 'signed')
        assert json.loads(dest.evaluate('() => migration.snapshot()')) == {'local': marker, 'state': None}
        dest.evaluate('raw => migration.restore(raw,true)', raw)
        ctx.close()

        ctx = launch()
        dest = document(ctx, 'signed')
        result = dest.evaluate('() => migration.snapshot()')
        copied = json.loads(result)['state']
        assert copied['user'] == state['user'] and copied['conflicts'] == [op] and copied['queue'] == []
        assert copied['needsRefresh'] and copied['window']['expires_at'] == '1970-01-01T00:00:00Z'
        dest.evaluate('raw => migration.restore(raw,true)', raw)
        assert dest.evaluate('() => migration.snapshot()') == result
        other = json.loads(raw)
        other['state']['user']['id'] = other['state']['window']['user_id'] = 7
        try:
            dest.evaluate('raw => migration.restore(raw,true)', json.dumps(other, separators=(',', ':')))
        except Error as error:
            assert 'Profile migration refused' in str(error)
        else:
            raise AssertionError('Unrelated account admitted')
        assert dest.evaluate('() => migration.snapshot()') == result
        assert document(ctx, 'legacy').evaluate('() => migration.snapshot()') == raw
        ctx.close()
    print('Chromium IndexedDB migration passed: persistent partial copy, quarantine, idempotence, account isolation')


if __name__ == '__main__':
    main()
