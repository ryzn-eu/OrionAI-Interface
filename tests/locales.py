import sys
from playwright.sync_api import sync_playwright
base=sys.argv[1].rstrip('/')
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox'])
 p=b.new_page(viewport={'width':390,'height':852})
 p.set_default_timeout(5000)
 p.on('pageerror',lambda e: print(e))
 calls=[]
 def intercept(r):
  if '/api/ui?' in r.request.url:return r.fulfill(status=503)
  if '/api/generate' in r.request.url:
   calls.append(r.request.post_data_json)
   return r.fulfill(json={'text':'Crea app'})
  if r.request.url.startswith(base):return r.continue_()
  return r.abort()
 p.route('**/*',intercept)
 for code in ['en','ar','ro','it']:
  p.goto(base+'/'+code+'/')
  p.wait_for_function('document.querySelector("#cards")?.children.length===5')
  assert p.locator('html').get_attribute('lang')==code
  print(p.url,p.inner_text('h1'),p.inner_text('#builder'))
  assert p.locator('html').get_attribute('dir')==('rtl' if code=='ar' else 'ltr')
  p.click('#localeCode')
  p.fill('.localePicker input','fr')
  p.locator('.localeList button').first.click()
  p.wait_for_function('document.documentElement.lang==="fr"')
  p.fill('#cmdInput','Crea app')
  p.click('#btnSend')
  p.wait_for_selector('.message.ai')
  assert calls[-1]['language']=='fr' and p.inner_text('.message.user')=='Crea app'
  p.evaluate("location.hash='privacy'")
  p.locator('.legalCopy').wait_for()
  p.click('#close')
