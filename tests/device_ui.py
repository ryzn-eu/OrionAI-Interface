"""Verify manual approval without connecting a physical test device."""
import sys
from playwright.sync_api import sync_playwright

base = sys.argv[1]
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path='/usr/bin/chromium', args=['--no-sandbox'])
    for width in [1280, 390]:
        page = browser.new_page(viewport={'width': width, 'height': 852})
        page.set_default_timeout(5000)
        commands = []

        def intercept(route):
            url = route.request.url
            if url.endswith('/api/usage'):
                return route.fulfill(json={
                    'plan': 'free', 'trial': True, 'devices': ['nativeIOS'],
                    'remaining': {'codex': None, 'credits': None, 'infinity': None},
                })
            if url.endswith('/api/desktop'):
                query = route.request.post_data_json
                command = query['action']
                commands.append(command)
                result = {
                    'ticket': 'test-session',
                    'testable': True,
                    'image': 'data:image/svg+xml,<svg xmlns="http://www.w3.org/2000/svg" width="300" height="500"></svg>',
                }
                if command == 'agent':
                    result['proposal'] = {'label': 'Aggiungi', 'nonce': 'test'}
                if command == 'approve':
                    assert query['nonce'] == 'test' and query['confirm']
                    result['steps'] = ['Premuto · Aggiungi']
                return route.fulfill(json=result)
            if url.startswith(base):
                return route.continue_()
            return route.abort()

        page.route('**/*', intercept)
        page.goto(base + '#prezzi')
        page.locator('.balances strong').first.wait_for()
        page.evaluate('location.hash="codexk"')
        page.locator('.codex select').select_option('nativeIOS')
        page.get_by_role('button', name='Avvia cloud', exact=True).click()
        page.get_by_role('button',name='Apri desktop').click()
        page.fill('.task', 'Premi Aggiungi')
        test_button = page.get_by_role('button', name='Test con agente')
        page.once('dialog', lambda d: d.dismiss())
        test_button.click()
        page.get_by_text('Azione annullata', exact=False).wait_for()
        assert commands == ['open', 'agent']
        page.once('dialog', lambda d: d.accept())
        test_button.click()
        page.get_by_text('Premuto · Aggiungi').wait_for()
        assert commands == ['open', 'agent', 'agent', 'approve']
        page.get_by_text('Prendi il controllo',exact=True).click()
        assert test_button.is_disabled()
        page.locator('.remoteScreen').click()
        page.get_by_text('Restituisci all’IA',exact=True).click()
        assert 'tap' in commands
        page.get_by_text('Riduci',exact=True).click()
        assert page.locator('.desktopSlot .remoteScreen').is_visible()
        print(width, 'OK')
        page.close()
