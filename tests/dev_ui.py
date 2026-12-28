"""Magicants DEV UI, real React/Wasm rendering and mocked generation."""
from playwright.sync_api import sync_playwright
import sys
base=sys.argv[1]
src='function App(){const [n,setN]=useCloudState(0);return <button onClick={()=>setN(n+1)}>{Rust.percent(n,4)}%</button>}'
with sync_playwright() as pw:
    b=pw.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox'])
    for width in (1280,390):
        p=b.new_page(viewport={'width':width,'height':852})
        p.set_default_timeout(3500)
        p.on('pageerror',lambda e: print(e))
        calls=[]
        def intercept(r):
            if r.request.url.endswith('/api/generate'):
                calls.append(r.request.post_data_json)
                return r.fulfill(json={'text':'Ecco il progetto.\n```tsx\n'+src+'\n```'})
            if r.request.url.startswith(base):return r.continue_()
            return r.abort()
        p.route('**/*',intercept)
        p.goto(base)
        p.wait_for_timeout(450)
        if width==1280:p.click('#builder')
        else:p.locator('#prompts button').first.evaluate('b=>b.click()')
        assert p.locator('#btnSend').get_attribute('data-shortcut')=='app' and not p.locator('#modal').is_visible()
        assert p.inner_text('#modelName')=='Orion Magicants'
        p.fill('#cmdInput','App contatore')
        p.click('#btnSend')
        p.click('.devBar button')
        assert calls[0]['shortcut']=='app' and calls[0]['key']=='mostro'
        p.wait_for_timeout(500)
        print(width,p.locator('.devProject small').inner_text())
        frame=p.frame_locator('.devProject iframe')
        frame.get_by_text('0%',exact=True).click()
        frame.get_by_text('25%',exact=True).wait_for()
        p.click('#pick')
        p.locator('#panel button').filter(has_text='Orion Magicants').click()
        assert p.locator('#btnSend').get_attribute('data-shortcut')==''
        p.close()
