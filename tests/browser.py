from playwright.sync_api import sync_playwright
import sys
calls=[]
def stub(r):
 u=r.request.url
 if u.endswith('/api/usage'):
  return r.fulfill(json={'plan':'free','trial':True,'remaining':{'codex':None,'credits':None,'infinity':None}})
 if u.endswith('/api/generate'):
  d=r.request.post_data_json
  if d['mode']!='chat':return r.fulfill(content_type='image/png' if d['mode']=='image' else 'video/mp4',body=b'fixture')
  if d.get('shortcut')=='app':
   return r.fulfill(json={'text':'```tsx\nfunction App(){const [v,setV]=useCloudState("Test");return <button onClick={()=>setV("42")}>{v}</button>}\n```'})
  return r.fulfill(json={'text':'**Risposta** <img onerror=alert(1)>','discussion':[{'model':'test','text':'ok'}]*2})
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
  assert p.locator('#cards button').count()==5
  p.click('#pick')
  menu=p.locator('#panel').inner_text()
  assert all('Orion '+name in menu for name in ['Flash','Advance','Pime','Magicants','Infinity'])
  assert not any(name in menu.lower() for name in ['deepseek','qwen','kimi','llama','glm','@cf/'])
  assert 'Crea app web' in menu
  p.click('#close')
  p.click('[data-key=mostro]')
  assert not p.locator('#link,input[type=password]').count()
  assert p.locator('.brand img').evaluate('e=>e.naturalWidth>0')
  p.click('#prompts button:first-child')
  assert p.locator('#btnSend').get_attribute('data-shortcut')=='app'
  assert not p.locator('#modal').is_visible()
  p.fill('#cmdInput','App di test')
  p.click('#btnSend')
  p.click('.devBar button:first-child')
  f=p.frame_locator('.devProject iframe')
  test=f.get_by_role('button',name='Test',exact=True)
  test.wait_for(state='visible')
  test.evaluate('e => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(() => resolve(true))))')
  test.click(timeout=3000)
  f.get_by_text('42').wait_for(state='visible')
  assert p.locator('.devProject iframe').get_attribute('sandbox')=='allow-scripts'
  assert p.evaluate("document.body.scrollWidth<=innerWidth+1")
  p.evaluate("document.getElementById('fresh').click()")
  assert p.locator('#btnSend').get_attribute('data-shortcut')==''
  p.click('#debate')
  p.fill('#cmdInput','Progetta un timer')
  p.click('#btnSend')
  p.wait_for_selector('#messages details',state='attached')
  assert p.locator('#messages details').count()==2
  assert p.locator('#messages .done').count()>=1
  assert not p.locator('#messages .working').count()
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
