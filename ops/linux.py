"""One disposable Linux VM per Orion account. Bind behind a private TLS proxy."""
import base64, json, os, re, secrets, time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from playwright.sync_api import sync_playwright

token = secrets.token_urlsafe(32)
prefix = '/session/' + secrets.token_urlsafe(24)
expires = time.time() + 1800
keys = dict(zip('\ue007\ue003\ue004\ue00c\ue015\ue013\ue012\ue014',
                ['Enter','Backspace','Tab','Escape','ArrowDown','ArrowUp','ArrowLeft','ArrowRight']))

def command(path, body):
    if path == '/orion/app':
        html = body['html']
        assert isinstance(html, str) and len(html) <= 65000
        page.goto('about:blank')
        page.set_content('<style>body{margin:0}iframe{border:none;width:100%;height:100%}</style><iframe sandbox="allow-scripts"></iframe>')
        page.locator('iframe').evaluate('(frame,src)=>frame.srcdoc=src', html)
    elif path == '/screenshot':
        return base64.b64encode(page.screenshot(timeout=5000)).decode()
    elif path == '/window/rect':
        return page.viewport_size
    elif path == '/actions':
        for step in body['actions'][0]['actions']:
            kind = step['type']
            if kind == 'pointerMove':
                if step.get('duration'):
                    page.mouse.wheel(0, -360 if step['y'] > 400 else 360)
                else:
                    page.mouse.move(step['x'],step['y'])
            elif kind == 'pointerDown':
                page.mouse.down()
            elif kind == 'pointerUp':
                page.mouse.up()
            elif kind == 'keyDown':
                value = step['value']
                if value in keys:
                    page.keyboard.press(keys[value])
                else:
                    page.keyboard.insert_text(value)
    elif path == '/elements':
        match = re.fullmatch(r'\[data-testid="([a-zA-Z0-9_-]+)"\]',body['value'])
        if match and page.frame_locator('iframe').get_by_test_id(match[1]).count()==1:
            return [{'element-6066-11e4-a52e-4f735466cecf':match[1]}]
        return []
    else:
        match = re.fullmatch(r'/element/([a-zA-Z0-9_-]+)/(displayed|enabled|click)',path)
        if not match:
            raise ValueError()
        target = page.frame_locator('iframe').get_by_test_id(match[1])
        return dict(displayed=target.is_visible, enabled=target.is_enabled, click=target.click)[match[2]]()

class Gateway(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass
    def do_GET(self):
        if not secrets.compare_digest(self.headers.get('Authorization',''),'Bearer '+token) or not self.path.startswith(prefix+'/') or time.time() >= expires:
            return self.send_error(403)
        try:
            size = int(self.headers.get('Content-Length',0))
            if not 0 <= size <= 500000:
                raise ValueError()
            value = command(self.path[len(prefix):],json.loads(self.rfile.read(size) or '{}'))
            payload = json.dumps({'value':value}).encode()
        except Exception:
            return self.send_error(400)
        self.send_response(200)
        self.send_header('Content-Type','application/json')
        self.send_header('Cache-Control','no-store')
        self.end_headers()
        self.wfile.write(payload)
    do_POST = do_GET

if __name__ == '__main__':
    origin = os.environ['ORION_ORIGIN'].rstrip('/')
    uid = os.environ['ORION_UID']
    with sync_playwright() as pw, HTTPServer(('127.0.0.1',8765),Gateway) as server:
        browser = pw.chromium.launch(executable_path=os.getenv('CHROMIUM'))
        page = browser.new_page(viewport={'width':1280,'height':800},offline=True,service_workers='block')
        page.set_default_timeout(4000)
        page.route('**/*',lambda route:route.abort())
        config = dict(url=origin+prefix,token=token,expires=datetime.fromtimestamp(expires,timezone.utc).isoformat(),orionApp=True)
        with open(os.open('device.json',os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600),'w') as f:
            json.dump({uid:{'linux':config}},f)
        server.timeout=1
        try:
            while time.time()<expires:
                server.handle_request()
        finally:
            browser.close()
            os.unlink('device.json')
