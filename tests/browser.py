from playwright.sync_api import sync_playwright
import sys
calls=[]
def stub(r):
 u=r.request.url
 if 'router.huggingface.co/v1/' in u:
  if 'documento HTML completo' in r.request.post_data:
   return r.fulfill(json={'choices':[{'message':{'content':'<html><body><button onclick="this.textContent=42">Test</button></body></html>'}}]})
  calls.append(r.request.post_data_json['model'])
  return r.fulfill(json={'choices':[{'message':{'content':'**Risposta** <img onerror=alert(1)>\n\n```js\nconst n=1;\n```'}}]})
 if 'huggingface.co/api/models/' in u:
  isvideo='Wan' in u
  return r.fulfill(json={'inferenceProviderMapping':{'fal-ai':{'status':'live','providerId':'fal-ai/'+('video' if isvideo else 'image'),'task':'text-to-video' if isvideo else 'text-to-image'}}})
 if 'router.huggingface.co/fal-ai' in u:
  typ='video' if 'video' in u else 'image'
  if r.request.method=='POST':return r.fulfill(json={'request_id':'123','status':'COMPLETED','response_url':'https://queue.fal.run/'+typ+'/123'})
  return r.fulfill(json={'images':[{'url':'https://fixture.test/image'}],'video':{'url':'https://fixture.test/video'}})
 if 'fixture.test/' in u:return r.fulfill(content_type='image/png' if 'image' in u else 'video/mp4',body=b'fixture')
 if u.startswith(base):return r.continue_()
 return r.abort()
base=sys.argv[1]
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox'])
 for width in [390,1280]:
  p=b.new_page(viewport={'width':width,'height':852})
  p.set_default_timeout(3500)
  p.route('**/*',stub)
  p.on('dialog',lambda d:d.accept())
  p.goto(base)
  p.wait_for_timeout(500)
  assert p.locator('#cards button').count()==4
  p.click('[data-key=mostro]')
  p.click('#link')
  p.fill('#panel input[type=password]','hf_testfixtureonly')
  p.click('#panel .primary')
  p.click('#prompts button:first-child')
  p.click('.atelier .primary')
  f=p.frame_locator('.atelier iframe')
  f.get_by_text('Test').click(timeout=3000)
  assert f.get_by_text('42').count()==1
  assert p.locator('.atelier iframe').get_attribute('sandbox')=='allow-scripts'
  assert p.evaluate("document.getElementById('modal').scrollWidth<=document.getElementById('modal').clientWidth+1")
  p.click('#close')
  p.click('#debate')
  p.fill('#cmdInput','Progetta un timer')
  p.click('#btnSend')
  p.wait_for_selector('#messages details',state='attached')
  assert p.locator('#messages details').count()==2
  assert p.locator('#messages [onerror]').count()==0
  for i,t in [(1,'img'),(2,'video')]:
   p.click('#mode')
   p.locator('#panel button').nth(i).click()
   p.fill('#cmdInput','Un tramonto')
   p.click('#btnSend')
   p.wait_for_selector('#messages '+t,state='attached')
  p.reload()
  p.wait_for_selector('#history button',state='attached')
  p.evaluate('document.querySelector("[data-panel=gallery]").click()')
  p.wait_for_selector('#panel video',state='attached')
  print(width,'OK')
  p.close()
