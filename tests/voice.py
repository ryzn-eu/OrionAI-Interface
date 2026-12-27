"""Exercise voice turn-taking through the actual model picker with synthetic speech events."""
import sys
from playwright.sync_api import sync_playwright
base=sys.argv[1]
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path='/usr/bin/chromium', args=['--no-sandbox'])
    for i,key in enumerate(['fast','smart','advance','mostro','infinity']):
        p=browser.new_page(viewport={'width':390 if i%2 else 1280,'height':852})
        p.set_default_timeout(4000)
        calls=[]
        def intercept(route):
            url=route.request.url
            if url.endswith('/api/generate'):
                calls.append(route.request.post_data_json)
                return route.fulfill(json={'text':'Risposta '+key})
            if url.endswith('/api/usage'):
                return route.fulfill(json={'plan':'free','trial':True})
            if url.startswith(base):
                return route.continue_()
            return route.abort()
        p.add_init_script('''
          window.turns=0;window.spoken=[];
          window.SpeechRecognition=class {
            start(){turns++;window.rec=this;}
            stop(){this.onend()}
            abort(){this.onend()}
          };
          window.say=()=>rec.onresult({results:[{0:{transcript:"Chi ti ha creato?"},isFinal:true}]});
          speechSynthesis.speak=u=>{spoken.push(u.text);setTimeout(()=>u.onend(),10)};
        ''')
        p.route('**/*',intercept)
        p.goto(base)
        p.wait_for_timeout(450)
        p.locator('#cards [data-key="'+key+'"]').evaluate('b=>b.click()')
        p.click('#voice')
        p.wait_for_function('turns===1')
        p.evaluate('say()')
        p.wait_for_function('turns===2')
        p.evaluate('say()')
        p.wait_for_function('turns===3')
        p.click('#voice')
        assert p.locator('#voiceState').is_hidden()
        assert p.evaluate('spoken')==['Risposta '+key]*2
        assert len(calls)==2 and len(calls[1]['history'])==3
        assert all(c['voice'] and c['key']==key for c in calls)
        print(key,'OK')
        p.close()
