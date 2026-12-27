from playwright.sync_api import sync_playwright
import sys
firebase="""export function initializeApp(){};export function getAuth(){};export function signInWithPopup(){};export class GoogleAuthProvider{};export function onAuthStateChanged(a,cb){setTimeout(()=>cb({uid:"test",displayName:"Orion"}),100)};export function signOut(){};export function getDatabase(){};export function ref(){};export async function set(){};export async function get(){return {exists:()=>false}};export function child(){};export function push(){};export function onValue(){};"""
calls=[]
def stub(r):
 u=r.request.url
 if 'gstatic.com/firebasejs/' in u:return r.fulfill(body=firebase,content_type='application/javascript')
 if 'router.huggingface.co/v1/' in u:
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
  p=b.new_page(viewport={'width':width,'height':820},ignore_https_errors=True)
  p.set_default_timeout(4500)
  p.route('**/*',stub)
  p.on('pageerror',lambda e: print('ERROR',str(e)[:160]))
  p.on('dialog',lambda d:d.accept())
  p.goto(base)
  p.wait_for_selector('.bubble')
  p.select_option('#modelSelector','mostro')
  p.click('#provider');p.fill('#token','hf_testfixtureonly');p.click('#linkToken')
  p.click('#debate')
  p.screenshot(path='/tmp/firstai.png')
  p.fill('#cmdInput','Test');p.click('#btnSend')
  p.wait_for_selector('.bubble details')
  assert p.locator('.bubble details').count()==2 and p.locator('.bubble img').count()==0
  print(width,calls[-3:],p.evaluate('document.body.scrollWidth'),flush=True)
  p.screenshot(path='/tmp/ai'+str(width)+'.png')
  for mode in ['image','video']:
   p.select_option('#mode',mode);p.fill('#cmdInput','paesaggio');p.click('#btnSend')
   p.wait_for_timeout(450)
   print(mode,p.locator('.bubble').last.inner_text()[:100],flush=True)
   p.wait_for_selector('.bubble '+('img' if mode=='image' else 'video'))
  p.close()
