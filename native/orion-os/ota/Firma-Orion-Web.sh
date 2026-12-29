#!/bin/bash
# Orion OS 22. Esportazione locale per il CMS web. Solo lettura del canale.
set -eu
exec /usr/bin/python3 -I - "$0" "$@" <<'ORION_CMR'
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

sys.path.insert(0, '/usr/lib/horizon-store')
try:
    import auto_update as au
    import repo_cmr as cmr
except ImportError as exc:
    raise SystemExit('Apri lo script su Orion OS 22 con Horizon Store 1.6.10 e il suo CMR.') from exc

REPO = 'https://auramusic-hrz-default-rtdb.europe-west1.firebasedatabase.app/horizonStore/v1/ota/manifest.json'
PUBLIC_SHA = 'd52de1916b6d7abf5610a06373671f5f11be5486334a20227e9fce155ed65fcc'
BASE = dict(revision=1797609028531, hash='8efb425e2f1a1b12c88305d208a1add114196558d5c550a9510c7886981220f6')
SUITE = 'orion-suite-ota'
KERNEL = 'orion-kernel-shield-dirtywrap'
COMPONENTS = {'orion-ai', 'orion-doc', 'orion-shell', 'orion-desktop-environment', 'filehub-pro'}


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


class Direct(urllib.request.HTTPRedirectHandler):
    # A Firebase request, especially an authenticated PUT, never follows a redirect.
    def redirect_request(self, *args, **kwargs):
        return None


def read_limited(response):
    raw = response.read(au.MAX_MANIFEST + 1)
    require(len(raw) <= au.MAX_MANIFEST, 'Registro o manifest troppo grande.')
    return raw


def verify(raw, pub):
    with tempfile.TemporaryDirectory() as work:
        return au.verify_envelope(raw, pub, work)


def live():
    cfg = au.trusted_config()
    pub = cfg['public_pem']
    require(cfg['repo'] == REPO and hashlib.sha256(pub.encode()).hexdigest() == PUBLIC_SHA,
            'Il canale o la chiave pubblica non corrispondono alla configurazione Orion OS 22.')
    request = urllib.request.Request(REPO, headers={'Cache-Control': 'no-cache', 'X-Firebase-ETag': 'true',
                                                     'Accept-Encoding': 'identity'})
    with urllib.request.build_opener(Direct()).open(request, timeout=30) as response:
        raw = read_limited(response)
        etag = response.headers.get('ETag')
    manifest, digest = verify(raw, pub)
    au.replay_check(manifest, digest, BASE)
    return dict(manifest=manifest, digest=digest, public=pub, etag=etag, envelope=json.loads(raw))


def already_live(manifest, row):
    found = next((p for p in manifest['packages'] if p['package'] == SUITE), None)
    if found is None:
        return False
    media = row['url'].replace('https://github.com/', 'https://media.githubusercontent.com/media/').replace('/raw/', '/')
    require(found['url'] in (row['url'], media) and
            all(found[k] == row[k] for k in ('arch','version','sha256','size','install_if_missing','show_in_bloom')),
            'Sul canale esiste una versione o configurazione differente della suite. Nessuna sostituzione.')
    return True


def plan(manifest, local, row):
    rows = {r['package']: r for r in manifest['packages']}
    require(KERNEL in rows, 'Il canale è cambiato. Controlla prima Kernel Shield.')
    require(not COMPONENTS.intersection(rows), 'Sono già presenti schede singole. Controlla il canale.')
    require(not already_live(manifest, row), 'La suite è già pubblicata.')
    require(local.get('repo', '') in ('', REPO), 'Il tuo CMR gestisce un altro canale.')
    previous = local.get('packages', [])
    require(isinstance(previous, list), 'Il registro locale non è valido.')
    seen = set()
    for old in previous:
        ident = old['package']
        require(ident not in seen and old == (row if ident == SUITE else rows.get(ident)),
                'Esiste una modifica locale a ' + ident + '. Registro lasciato intatto.')
        seen.add(ident)
    local_revision = local.get('revision', 0)
    require(type(local_revision) is int and local_revision >= 0, 'Revisione locale non valida.')
    revision = max(manifest['revision'], local_revision)
    packages = [*manifest['packages'], row]
    registry = dict(local, repo=REPO, revision=revision, packages=packages)
    # Keep every signed entry and the existing expiry. Do not extend unrelated releases.
    payload = dict(manifest, revision=revision+1, packages=packages)
    au.validate_payload(payload)
    return registry, payload


def verify_archive(row, supplied, launcher, notify, cache=None):
    name = row['url'].rsplit('/', 1)[1]
    path = supplied or launcher.with_name(name)
    if supplied is None and not path.exists() and cache is not None and (cache/name).is_file():
        path = cache/name
    with tempfile.TemporaryDirectory(dir=cache) as folder:
        if supplied is None and not path.exists():
            notify('Scarico e verifico l’OEX da GitHub · 169,9 MB…')
            path = Path(folder)/name
            # The desktop process can use the administrator's HTTPS proxy.
            au.OPENER = urllib.request.build_opener(au.HTTPSOnly())
            au.download(row, path)
        require(path.is_file() and path.stat().st_size == row['size'] and au.digest(path) == row['sha256'],
                'L’OEX locale è incompleto o modificato. Usa il file originale della release.')
        require(cmr.archive_row(path, row['name'], row['url'], row['icon'], True, False) == row,
                'I metadati OEX non coincidono con il registro.')
        if cache is not None and path.parent == Path(folder):
            path.replace(cache/name)


ROW=json.loads(r'''{
  "package": "orion-suite-ota",
  "version": "0.2.2",
  "arch": "amd64",
  "name": "Orion OS · Assistente e aggiornamento unificato",
  "url": "https://github.com/ryzn-eu/OrionAI-Interface/raw/e652bf80b7d323a9c81e66cd1f4481c05c864598/OrionSuite-OTA_0.2.2_amd64.oex",
  "icon": "",
  "sha256": "37890d0b0ca3260a3e0463f087255e05acfb1ba7c85f6e3229a7cf84a878ad4e",
  "size": 169851072,
  "install_if_missing": true,
  "show_in_bloom": false
}
''')

def match(key, pub):
    require(key.is_file() and key.stat().st_size < 65536, 'Seleziona il PEM originale di Horizon.')
    p = subprocess.run(['/usr/bin/openssl','pkey','-in',str(key),'-passin','pass:','-pubout'],
                       capture_output=True, text=True, timeout=12, stdin=subprocess.DEVNULL)
    require(p.returncode==0 and p.stdout==pub,
            'Chiave diversa, cifrata o non leggibile. Serve il PEM Ed25519 originale usato per Kernel Shield 1.1.3.')

def export(snapshot, key, parent):
    pub=snapshot['public']
    match(key,pub)
    current=live()
    require(current['digest']==snapshot['digest'], 'Il canale è cambiato. Riapri lo script.')
    data=current['manifest']
    _,payload=plan(data,{'revision':int(time.time()*1000)-1},ROW)
    env=cmr.sign_manifest(payload,key)
    check,h=verify(json.dumps(env).encode(),pub)
    require(check==payload and check['packages']==data['packages']+[ROW], 'Manifest diverso dalla bozza.')
    au.replay_check(check,h,dict(revision=data['revision'],hash=snapshot['digest']))
    dest=Path(tempfile.mkdtemp(prefix='Orion-OTA-0.2.2-',dir=parent))
    au.atomic_json(dest/'updates.json',dict(repo=REPO,public_pem=pub),0o600)
    au.atomic_json(dest/'horizon-updates.json',env,0o600)
    return dest

def start_folder():
    home=Path.home()
    try:
        folder=subprocess.check_output(['/usr/bin/xdg-user-dir','DOWNLOAD'], text=True, timeout=3).strip()
        if folder and Path(folder).is_absolute() and Path(folder).is_dir() and Path(folder)!=home:
            return Path(folder)
    except (OSError,subprocess.SubprocessError):
        pass
    return next((home/n for n in ('Downloads','Scaricati','Download') if (home/n).is_dir()),home)

def main():
    from tkinter import filedialog, messagebox
    tk=cmr.tk
    root=tk.Tk()
    root.title('Orion Suite 0.2.2 · CMS web')
    root.withdraw()
    try:
        require(os.geteuid()!=0,'Avvia come utente normale, senza sudo.')
        chosen=filedialog.askopenfilename(parent=root, initialdir=str(start_folder()),
            title='Scegli il PEM privato di Kernel Shield 1.1.3 · tutti i file',
            filetypes=[('Tutti i file','*'),('Chiave originale','*.pem *.PEM *.key')])
        if not chosen:return
        key=Path(chosen)
        root.geometry('580x165')
        root.configure(bg='#101b33')
        status=tk.StringVar(value='Controllo il canale firmato di Horizon Store…')
        tk.Label(root,text='Orion Suite 0.2.2   /   CMS web',fg='#85e5ff',bg='#101b33',font=('Sans',15,'bold')).pack(pady=(18,9))
        tk.Label(root,textvariable=status,fg='#ffffff',bg='#101b33',wraplength=535,font=('Sans',11)).pack()
        progress=cmr.ttk.Progressbar(root,mode='indeterminate',length=500)
        progress.pack(pady=14)
        progress.start(15)
        root.deiconify()
        import queue
        events=queue.Queue()
        def work():
            try:
                snap=live()
                plan(snap['manifest'],{},ROW)
                match(key,snap['public'])
                events.put(('info','Controllo l’archivio della suite…'))
                verify_archive(ROW,None,Path(sys.argv[1]).resolve(),lambda m:events.put(('info',m)),None)
                events.put(('ready',snap))
            except Exception as e:events.put(('error',str(e)))
        threading.Thread(target=work,daemon=True).start()
        def poll():
            if events.empty():
                root.after(100,poll)
                return
            action,msg=events.get()
            if action=='info':
                status.set(msg)
                root.after(100,poll)
                return
            progress.stop()
            try:
                if action=='error':raise ValueError(msg)
                names='\n'.join(r['package']+'  '+r['version'] for r in msg['manifest']['packages'])
                if not messagebox.askyesno('Firma locale','Conserva queste voci\n'+names+'\n\nAggiungi orion-suite-ota 0.2.2 (amd64) e firma il manifest?\n\nNessuna pubblicazione automatica.',parent=root):return
                status.set('Verifico la firma e salvo i due file…')
                root.update_idletasks()
                folder=export(msg,key,Path.home())
                try:subprocess.Popen(['xdg-open',str(folder)])
                except OSError:pass
                messagebox.showinfo('Manifest verificato','File pronti in\n'+str(folder)+'\n\nConfigurazione pubblica → updates.json\nManifest firmato → horizon-updates.json\n\nNel CMS verifica la firma prima di pubblicare.',parent=root)
            except Exception as e:messagebox.showerror('Horizon Store',str(e),parent=root)
            finally:root.destroy()
        root.after(100,poll)
        root.mainloop()
    except Exception as e:messagebox.showerror('Horizon Store',str(e),parent=root)

if __name__=='__main__':main()
ORION_CMR
