#!/usr/bin/python3 -I
"""Horizon OTA for OrionOS 22. Read only unless --pubblica is explicitly supplied."""
import getpass,io,shlex,tarfile,warnings
from pathlib import Path
import base64,hashlib,json,os,re,subprocess,sys,tempfile,time,urllib.error,urllib.parse,urllib.request
CONFIG={'repo': 'https://auramusic-hrz-default-rtdb.europe-west1.firebasedatabase.app/horizonStore/v1/ota/manifest.json', 'public_pem': '-----BEGIN PUBLIC KEY-----\nMCowBQYDK2VwAyEAQVGDBAn8ZmWMd9bJmDJRL0k/sxLF2CFXKmH1ZLHuG8M=\n-----END PUBLIC KEY-----\n'}
ROWS=[{'name': 'Updater OrionOS', 'package': 'horizon-updater', 'version': '1.1.1', 'icon': '', 'arch': 'amd64', 'install_if_missing': True, 'show_in_bloom': False, 'sha256': '5470cb9d09172873751acce4a13d29d63652e973cbe8e47947153d0f4e475815', 'size': 12328, 'url': 'https://raw.githubusercontent.com/ryzn-eu/OrionAI-Interface/12709e2e7a8e78e55704c432e71d89dc0707f807/ota/horizon-1.6.12/horizon-updater_1.1.1_amd64.oex'}, {'name': 'Horizon Store', 'package': 'horizon-store', 'version': '1.6.12', 'icon': '', 'arch': 'amd64', 'install_if_missing': False, 'show_in_bloom': False, 'sha256': '2e74204bfd09cc083fddf310c03bb63e62045cacf1e0d742eca47be44c8aedc9', 'size': 2425640, 'url': 'https://raw.githubusercontent.com/ryzn-eu/OrionAI-Interface/12709e2e7a8e78e55704c432e71d89dc0707f807/ota/horizon-1.6.12/horizon-store_1.6.12_amd64.oex'}]
BASE='4b7d4bb8b5c88195f9c895feab3ec953100e80754b37d68dfb92e0f55148bd2f'
URL = CONFIG['repo']
class Stop(Exception): pass
def check(ok, msg):
    if not ok: raise Stop(msg)
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*a,**kw): return None
client=urllib.request.build_opener(NoRedirect())
def verify(env):
    check(set(env)=={'payload','signature','algorithm'} and env['algorithm']=='Ed25519',
          'Formato del canale diverso da quello previsto.')
    data=base64.b64decode(env['payload'],validate=True)
    sig=base64.b64decode(env['signature'],validate=True)
    with tempfile.TemporaryDirectory() as d:
        paths=[Path(d)/x for x in ('pub','data','sig')]
        for p,b in zip(paths,(CONFIG['public_pem'].encode(),data,sig)): p.write_bytes(b)
        proc=subprocess.run(['/usr/bin/openssl','pkeyutl','-verify','-pubin','-inkey',paths[0],
                             '-rawin','-in',paths[1],'-sigfile',paths[2]],capture_output=True,timeout=10)
        check(proc.returncode==0,'Firma Ed25519 non valida o OpenSSL incompatibile.')
    return json.loads(data),hashlib.sha256(data).hexdigest()
def read_channel():
    req=urllib.request.Request(URL,headers={'X-Firebase-ETag':'true','Cache-Control':'no-cache'})
    with client.open(req,timeout=25) as resp:
        check(resp.status==200,'Lettura del canale non riuscita.')
        env=json.loads(resp.read(262144))
        tag=resp.headers.get('ETag','')
    current,digest=verify(env)
    return current,digest,tag

def plan():
    live,digest,tag=read_channel()
    check(live['expires']>time.time(),'Il manifest è scaduto. Verifica ora e data del PC.')
    if all(r in live['packages'] for r in ROWS):return None
    check(digest==BASE,'Canale cambiato. Invio bloccato per non eliminare rilasci successivi.')
    check(re.fullmatch(r'"?[a-zA-Z0-9+/_=-]{8,180}"?',tag),'ETag Firebase non disponibile.')
    live['packages']=[ROWS[0],*live['packages'],ROWS[1]]
    live['revision']=max(live['revision']+1,int(time.time()*1000))
    return live,tag
def sign(payload,key):
    raw=json.dumps(payload,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
    with tempfile.TemporaryDirectory() as d:
        path=Path(d)/'manifest'
        path.write_bytes(raw)
        proc=subprocess.run(['/usr/bin/openssl','pkeyutl','-sign','-inkey',str(key),'-rawin','-in',str(path)],
                 stdin=subprocess.DEVNULL,capture_output=True,timeout=12)
        check(proc.returncode==0,'Il file selezionato non è una chiave privata Ed25519 utilizzabile. Seleziona il PEM originale del CMR.')
        env={'algorithm':'Ed25519','payload':base64.b64encode(raw).decode(),'signature':base64.b64encode(proc.stdout).decode()}
        checked,digest=verify(env)
        check(checked==payload,'Manifest firmato diverso da quello atteso.')
    return env,digest
def fetch_packages():
    packages=[]
    for row in ROWS:
        info('Verifico '+row['name']+' su GitHub…')
        for n in range(3):
            try:
                with client.open(row['url'],timeout=45) as response:raw=response.read(row['size']+1)
                break
            except OSError:
                if n==2:raise Stop('Download non riuscito. Riprova quando la connessione è stabile.') from None
                time.sleep(2**n)
        check(len(raw)==row['size'] and hashlib.sha256(raw).hexdigest()==row['sha256'],'File diverso dalla release. Operazione bloccata.')
        packages.append(raw)
    return packages
def authenticate(email,password,web_key):
    body=json.dumps({'email':email,'password':password,'returnSecureToken':True}).encode()
    req=urllib.request.Request('https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword?key='+web_key,
          data=body,headers={'Content-Type':'application/json'})
    try:
        with client.open(req,timeout=30) as resp:token=json.load(resp).get('idToken')
    except urllib.error.HTTPError:raise Stop('Accesso amministratore rifiutato da Firebase.') from None
    check(token,'Accesso Firebase incompleto. Nessun invio.')
    return token
def publish(env,digest,tag,token):
    current,h,now=read_channel()
    if h==digest:return
    check(now==tag and h==BASE,'Il canale è cambiato durante la firma. Nessun invio.')
    req=urllib.request.Request(URL+'?auth='+urllib.parse.quote(token,safe=''),method='PUT',
        data=json.dumps(env,separators=(',',':')).encode(),headers={'Content-Type':'application/json','If-Match':tag})
    try:
        with client.open(req,timeout=40) as r:r.read(65536)
    except urllib.error.HTTPError as ex:
        if ex.code in (401,403):raise Stop('Firebase ha negato la scrittura. Verifica i permessi amministrativi.') from None
        if ex.code==412:raise Stop('Conflitto. Firebase ha preservato il canale più recente.') from None
    except OSError:pass
    for wait in (0,2,4):
        time.sleep(wait)
        try:
            if read_channel()[1]==digest:return
        except OSError:pass
    raise Stop('Esito non confermato. Usa --verifica prima di riprovare.')
def info(s):
    print(s,flush=True)

def web_config(archive):
    """Read only the public web-client configuration in the verified Store."""
    with tempfile.TemporaryDirectory() as d:
        path=Path(d)/'store.deb'
        path.write_bytes(archive)
        tar=subprocess.run(['/usr/bin/dpkg-deb','--fsys-tarfile',path],stdout=subprocess.PIPE,check=True,timeout=25)
        with tarfile.open(fileobj=io.BytesIO(tar.stdout)) as files:
            html=files.extractfile('./usr/lib/horizon-store/desktop.html').read().decode()
        config=json.JSONDecoder().raw_decode(html.split('const config = ',1)[1])[0]
        check(config['projectId']=='auramusic-hrz' and config['databaseURL'].rstrip('/')+'/horizonStore/v1/ota/manifest.json'==URL,
              'La configurazione del progetto Firebase non corrisponde al canale.')
        return config['apiKey']

def is_original(path):
    try:
        if not path.is_file() or path.stat().st_size>65536:return False
        p=subprocess.run(['/usr/bin/openssl','pkey','-in',str(path),'-passin','pass:','-pubout'],
                         stdin=subprocess.DEVNULL,capture_output=True,text=True,timeout=5)
        return p.returncode==0 and p.stdout.strip()==CONFIG['public_pem'].strip()
    except (OSError,ValueError,subprocess.TimeoutExpired):
        return False

def select_key(home):
    try:
        import tkinter as tk
        from tkinter import filedialog,messagebox
    except ImportError:
        return None
    root=None
    try:
        root=tk.Tk()
        root.withdraw()
        root.attributes('-topmost',True)
        directory=next((home/n for n in ('Scaricati','Downloads','Download') if (home/n).is_dir()),home)
        while True:
            chosen=filedialog.askopenfilename(parent=root,initialdir=str(directory),
                title='Horizon · Seleziona il PEM originale e premi Apri',
                filetypes=[('Tutti i file','*'),('Chiavi PEM',('*.pem','*.PEM','*.key'))])
            check(chosen,'Annullato. Nessun aggiornamento inviato.')
            path=Path(chosen)
            if is_original(path):return path
            directory=path.parent
            if not messagebox.askretrycancel('Horizon · Firma non riconosciuta',
                    'Scegli il PEM privato originale di Horizon. Il file selezionato non corrisponde alla chiave pubblica del canale oppure è protetto da una passphrase.',
                    parent=root):
                raise Stop('Annullato. Nessun aggiornamento inviato.')
    except tk.TclError:
        return None
    finally:
        if root is not None:
            try:root.destroy()
            except tk.TclError:pass

def signing_key():
    home=Path.home()
    # Only conventional CMR paths and exact filenames, never upload any key.
    for folder in (home/'.local/share/horizon-repo-publisher',home/'Scaricati',
                   home/'Downloads',home/'Download',home/'Documenti',home/'Desktop',home/'Scrivania',home):
        key=folder/'signing.pem'
        if is_original(key):return key
    info('Scegli il PEM originale nella finestra e premi Apri. La chiave resta sul PC.')
    selection=select_key(home)
    if selection is not None:return selection
    answer=input('Finestra non disponibile. Incolla il percorso completo del file PEM oppure premi Invio per annullare: ').strip()
    check(answer,'Nessuna pubblicazione. Serve la chiave originale sul PC amministrativo.')
    path=Path(answer).expanduser()
    if not path.is_file():
        bits=shlex.split(answer)
        check(len(bits)==1,'Percorso non valido.')
        path=Path(bits[0]).expanduser()
    check(is_original(path),'Il file non corrisponde alla chiave di produzione o richiede una passphrase. Nessun invio.')
    return path

def main(args):
    check(args in ([],['--verifica'],['--pubblica']), 'Usa --verifica o --pubblica.')
    info('Horizon Store · Controllo firma e canale Firebase…')
    current=plan()
    if not current:
        info('Store 1.6.12 e Updater 1.1.1 già pubblicati. Nessun invio.')
        return
    payload,tag=current
    info('Canale attivo · Kernel Shield 1.1.3 e Orion Suite 0.2.2.')
    if args!=['--pubblica']:
        web_config(fetch_packages()[1])
        info('OEX verificati. Store 1.6.12 e Updater 1.1.1 ancora da pubblicare.')
        return
    check(sys.stdin.isatty() and os.geteuid()!=0,'Usa una scheda interattiva di Orion Shell, senza sudo.')
    check(input('Pubblicare Store 1.6.12 e Updater 1.1.1 su tutti i PC compatibili mantenendo Shield e Suite? [s/N] ').strip().lower() in ('s','si','sì'),'Annullato.')
    key=signing_key()
    web_key=web_config(fetch_packages()[1])
    env,digest=sign(payload,key)
    info('Firma verificata. Accesso amministratore Firebase.')
    email=input('Email amministratore Horizon: ').strip()
    check('@' in email,'Accesso annullato.')
    with warnings.catch_warnings():
        warnings.simplefilter('error',getpass.GetPassWarning)
        password=getpass.getpass('Password Firebase (invisibile): ')
    check(password,'Accesso annullato.')
    token=authenticate(email,password,web_key)
    del password
    publish(env,digest,tag,token)
    info('PUBBLICATO E VERIFICATO — Horizon Store 1.6.12 + Updater 1.1.1. Shield e Suite conservati.')

if __name__=='__main__':
    try:main(sys.argv[1:])
    except Stop as e:sys.exit(str(e))
    except (EOFError,KeyboardInterrupt):sys.exit('Interrotto. Verifica il canale prima di riprovare.')
    except getpass.GetPassWarning:sys.exit('Password non richiesta perché non è possibile nasconderla in questo terminale.')
    except (OSError,subprocess.SubprocessError):sys.exit('Problema di rete o di lettura locale. Verifica il canale con --verifica.')
    except (KeyError,ValueError,IndexError,TypeError,tarfile.TarError):sys.exit('Dati del canale o del pacchetto non validi.')
