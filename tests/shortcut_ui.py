"""Verify actual shortcut clicks and the UI payload, without generating paid media."""
import sys
from playwright.sync_api import sync_playwright, expect

base=sys.argv[1].rstrip('/')
public=base.startswith('https://')
options=['--no-sandbox']
if public and len(sys.argv)>2:
    options.append('--proxy-server='+sys.argv[2])
actions=['app','image','write','video','analyze','plan']
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path='/usr/bin/chromium',args=options)
    for width in [1280,390]:
        page=browser.new_page(viewport={'width':width,'height':852},ignore_https_errors=public)
        page.set_default_timeout(12000 if public else 4500)
        calls=[]
        def intercept(r):
            if r.request.url.endswith('/api/generate'):
                calls.append(r.request.post_data_json)
                return r.fulfill(json={'text':'OK'})
            if r.request.url.endswith('/api/usage'):
                return r.fulfill(json={'plan':'free','trial':True,'devices':[]})
            if r.request.url.startswith(base+'/'):return r.continue_()
            return r.abort()
        page.route('**/*',intercept)
        page.goto(base+('/it/' if public else '/'))
        page.locator('#prompts button').first.wait_for()
        page.wait_for_timeout(500)
        arrow=page.locator('#btnSend svg').inner_html()
        form=page.locator('#cmdInput')
        submit=page.locator('#btnSend')
        def check(action,draft):
            assert form.input_value()==draft
            assert not page.locator('#modal').is_visible()
            assert not page.locator('#devBadge').count()
            assert page.locator('#messages').inner_text()==''
            assert submit.get_attribute('data-shortcut')==action
            assert page.locator('#btnSend svg').inner_html()!=arrow
            if action=='app':
                assert page.inner_text('#modelName')=='Orion Magicants'
                expect(submit).to_have_css('background-color', 'rgb(100, 230, 172)')
        for i,action in enumerate(actions):
            if i==3:page.click('#refresh')
            draft='Prova '+action
            form.fill(draft)
            page.click(f'#prompts [data-shortcut="{action}"]')
            check(action,draft)
            assert len(calls)==i
            if i%2:form.press('Enter')
            else:submit.click()
            page.wait_for_selector('.message.ai')
            assert calls[-1]['history']==[{'sender':'user','text':draft}],calls[-1]
            assert calls[-1]['shortcut']==action
            assert page.locator('.message.user').inner_text()==draft
            if width==1280:page.click('#new')
            else:page.click('#fresh')
            assert page.locator('#btnSend svg').inner_html()==arrow
        form.fill('Bozza')
        if width==390:page.click('#menu')
        page.click('#builder')
        check('app','Bozza')
        page.click('#cards [data-key=mostro]')
        assert page.locator('#btnSend svg').inner_html()==arrow
        assert form.input_value()=='Bozza'
        form.press('Enter')
        page.wait_for_selector('.message.ai')
        assert calls[-1]['shortcut']==''
        print(width,base,'OK',flush=True)
        page.close()
