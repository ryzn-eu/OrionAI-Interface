"""Start the loopback gateway and exercise a real HTML app in offline Chromium."""
import json, os, shutil, subprocess, sys, tempfile, time
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError

script = Path(__file__).resolve().parents[1] / 'ops/linux.py'
with tempfile.TemporaryDirectory() as work:
    process = subprocess.Popen([sys.executable,script],cwd=work,env={
        **os.environ,'ORION_UID':'test','ORION_ORIGIN':'http://127.0.0.1:8765',
        'CHROMIUM':shutil.which('chromium')})
    try:
        config=Path(work)/'device.json'
        for _ in range(100):
            if config.exists() or process.poll() is not None:
                break
            time.sleep(.1)
        device=json.loads(config.read_text())['test']['linux']
        def send(path,body=None):
            data=json.dumps(body).encode() if body else None
            req=Request(device['url']+path,data,{'Authorization':'Bearer '+device['token']})
            return json.load(urlopen(req,timeout=8))['value']
        try:
            urlopen(device['url']+'/screenshot')
            raise AssertionError('missing authentication')
        except HTTPError as e:
            assert e.code==403
        send('/orion/app',{'html':'<button data-testid="start" onclick="this.textContent=123456">Start</button>'})
        before=send('/screenshot')
        assert send('/elements',{'value':'[data-testid="start"]'})
        send('/element/start/click',{})
        assert before!=send('/screenshot')
        print('Linux OK')
    finally:
        process.terminate()
        process.wait()
