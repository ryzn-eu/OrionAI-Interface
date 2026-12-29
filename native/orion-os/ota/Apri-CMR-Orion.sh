#!/bin/bash
# Orion OS 22. Registra la suite nel CMR. Solo un'azione esplicita pubblica sul canale.
set -eu
exec /usr/bin/python3 -I - "$0" "$@" <<'ORION_CMR'
import argparse
import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import textwrap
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
SEED_URL = ('https://raw.githubusercontent.com/ryzn-eu/OrionAI-Interface/'
            '8498f605b772b74c4c520b4317b740abca1a4cea/native/orion-os/ota/releases.json')
SEED_SHA = '17c01ebd9cec016060e248d1842a7f350ea353f0b9f436ca5fd5a7a8eb0e01ca'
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


def release(launcher):
    """The input is the full CMR profile, not a row typed into a widget."""
    source = launcher.with_name('releases.json')
    if source.is_file() and source.resolve() != (cmr.HOME/'releases.json').resolve():
        require(source.stat().st_size <= au.MAX_MANIFEST, 'Registro locale troppo grande.')
        raw = source.read_bytes()
    else:
        with urllib.request.build_opener(Direct()).open(SEED_URL, timeout=30) as response:
            raw = read_limited(response)
    require(hashlib.sha256(raw.replace(b'\r\n', b'\n')).hexdigest() == SEED_SHA,
            'Il registro accanto allo script non è quello della release. Usa il kit originale.')
    seed = json.loads(raw)
    require(seed['repo'] == REPO and seed['revision'] == BASE['revision'], 'Canale di origine inatteso.')
    au.validate_payload(dict(schema=1, revision=seed['revision'], expires=int(time.time())+86400,
                             packages=seed['packages']))
    rows = {r['package']: r for r in seed['packages']}
    require(set(rows) == {KERNEL, SUITE}, 'Deve esserci una sola suite insieme a Kernel Shield.')
    return rows[SUITE]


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


def disk(path):
    if path.is_symlink():
        raise ValueError('Collegamento simbolico non ammesso per il registro locale.')
    return path.read_bytes() if path.exists() else None


@contextlib.contextmanager
def locked():
    home = cmr.HOME
    home.mkdir(parents=True, mode=0o700, exist_ok=True)
    require(not home.is_symlink() and home.stat().st_uid == os.getuid(), 'Cartella CMR non valida.')
    home.chmod(0o700)
    fd = os.open(home/'.orion-ota.lock', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd,'r+') as guard:
        try:
            fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ValueError('Un’altra preparazione è in corso.') from exc
        yield home


def store(db, before, registry):
    require(disk(db) == before, 'Il registro CMR è cambiato. Riapri la procedura.')
    if before is not None:
        if json.loads(before) == registry:
            return
        backup = Path(tempfile.mkdtemp(prefix='prima-di-orion-022-', dir=db.parent))/'releases.json'
        backup.write_bytes(before)
        backup.chmod(0o600)
    require(disk(db) == before, 'Modifica concorrente del registro CMR. Ripeti il controllo.')
    au.atomic_json(db, registry, 0o600)


def sign(snapshot, payload, home):
    key = home/'signing.pem'
    require(key.is_file() and not key.is_symlink() and key.stat().st_uid == os.getuid()
            and cmr.pubkey(key) == snapshot['public'],
            'La chiave di produzione non è disponibile o non corrisponde. Usa il PC di pubblicazione originale.')
    envelope = cmr.sign_manifest(payload, key)
    verified, digest = verify(json.dumps(envelope).encode(), snapshot['public'])
    require(verified == payload, 'Il manifest firmato non coincide con la bozza.')
    au.replay_check(verified, digest, dict(revision=snapshot['manifest']['revision'], hash=snapshot['digest']))
    return envelope, digest


def google_access():
    # Use only the publisher's already-authorized Google Cloud CLI. Never prompt for credentials.
    cli = shutil.which('gcloud')
    require(cli, 'Google Cloud CLI non è disponibile per l’invio diretto.')
    try:
        rsp = subprocess.run([cli, 'auth', 'print-access-token', '--quiet'], capture_output=True,
                             stdin=subprocess.DEVNULL, text=True, timeout=30, check=True)
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError('Accesso Google Cloud non disponibile per l’invio diretto.') from exc
    token = rsp.stdout.strip()
    require(bool(token) and all(32 < ord(c) < 127 for c in token), 'Sessione Google Cloud non valida.')
    return token


def publish(snapshot, envelope, digest):
    tag = snapshot['etag']
    require(isinstance(tag, str) and re.fullmatch(r'"?[a-zA-Z0-9+/_=-]{8,180}"?', tag),
            'Firebase non ha fornito un ETag utilizzabile. Nessuna scrittura.')
    bearer = google_access()
    current = live()
    require(current['digest'] == snapshot['digest'] and current['etag'] == tag,
            'Il canale è cambiato. Genera un nuovo file dalla versione attuale.')
    raw = json.dumps(envelope, separators=(',',':')).encode('ascii')
    request = urllib.request.Request(REPO, data=raw, method='PUT',
        headers={'Content-Type':'application/json', 'If-Match': tag, 'Authorization':'Bearer '+bearer})
    try:
        with urllib.request.build_opener(Direct()).open(request, timeout=40) as response:
            require(response.status == 200, 'Esito Firebase incerto. Controlla il canale prima di riprovare.')
    except urllib.error.HTTPError as exc:
        if exc.code == 412:
            raise ValueError('Conflitto di revisione. Firebase ha preservato il canale più recente.') from None
        if exc.code in (401, 403):
            raise ValueError('Firebase ha negato la scrittura all’account Google Cloud attivo.') from None
        raise ValueError(f'Firebase ha risposto con errore HTTP {exc.code}. Controlla il canale.') from None
    except OSError as exc:
        raise ValueError('Esito dell’invio incerto. Verifica il canale prima di riprovare.') from exc
    try:
        reread = live()
    except Exception as exc:
        raise ValueError('Invio effettuato. Rilettura del canale non riuscita, verifica prima di riprovare.') from exc
    require(reread['digest'] == digest and reread['envelope'] == envelope,
            'La rilettura mostra un manifest differente. Non ripubblicare senza controllare.')
    return reread


def advance(snapshot, row, action, describe=None):
    with locked() as home:
        db = home/'releases.json'
        before = disk(db)
        local = json.loads(before) if before is not None else {}
        registry, payload = plan(snapshot['manifest'], local, row)
        require(live()['digest'] == snapshot['digest'], 'Il canale è cambiato durante la preparazione. Ripeti il controllo.')
        folder = home/'orion-suite-0.2.2'
        folder.mkdir(exist_ok=True, mode=0o700)
        require(not folder.is_symlink() and folder.stat().st_uid == os.getuid(), 'Cartella di esportazione non valida.')
        folder.chmod(0o700)
        last = folder/'ultimo-canale.json'
        if last.exists():
            au.replay_check(snapshot['manifest'], snapshot['digest'], json.loads(disk(last)))
        au.atomic_json(last, dict(revision=snapshot['manifest']['revision'], hash=snapshot['digest']), 0o600)
        # Keep each outgoing generation separate. Never leave an old signed file beside a newer draft.
        preview = folder/'manifest-da-firmare.json'
        if action == 'prepara':
            store(db, before, registry)
            au.atomic_json(preview, payload, 0o600)
            return 'Registro CMR aggiornato. Kernel Shield e Orion Suite sono già inseriti.\nNessun invio al canale.'
        require(action in ('esporta', 'pubblica'), 'Azione non valida.')
        envelope, digest = sign(snapshot, payload, home)
        rev = payload['revision']
        destination = folder/str(rev)
        require(not destination.exists(), 'Questa revisione è già stata esportata. Verifica il registro locale.')
        # Reserve the revision before making the signed file available to another process.
        store(db, before, dict(registry, revision=rev))
        destination.mkdir(mode=0o700)
        archive_dir = folder/'precedenti'
        archive_dir.mkdir(mode=0o700, exist_ok=True)
        require(not archive_dir.is_symlink() and archive_dir.stat().st_uid == os.getuid(), 'Cartella di backup non valida.')
        au.atomic_json(archive_dir/f'prima-di-{rev}.json', snapshot['envelope'], 0o600)
        au.atomic_json(preview, payload, 0o600)
        exported = destination/'horizon-updates.json'
        au.atomic_json(exported, envelope, 0o600)
        if action == 'esporta':
            return f'Firma verificata. Revisione {rev}.\nFile per il CMS\n{exported}\nNessun invio al canale.'
        try:
            after = publish(snapshot, envelope, digest)
        except Exception as exc:
            raise ValueError(f'{exc}\nFile firmato conservato in\n{exported}\nRicontrolla il canale prima di usarlo.') from exc
        au.atomic_json(last, dict(revision=rev, hash=after['digest']), 0o600)
        if describe is not None:
            describe(after['manifest'], row)
        return f'Pubblicazione verificata su Horizon Store. Revisione {rev}.\nOrion Suite 0.2.2 e Kernel Shield presenti.'


def execute(launcher, supplied, action, notify=print, cache=None, describe=None):
    if action != 'verifica':
        require(os.geteuid() != 0, 'Apri il CMR come utente normale.')
    notify('Verifico il registro della release e la firma del canale…')
    row = release(launcher)
    snapshot = live()
    manifest = snapshot['manifest']
    if describe is not None:
        describe(manifest, row)
    if already_live(manifest, row):
        return f'Orion Suite 0.2.2 è già sul canale firmato. Revisione {manifest["revision"]}. Nessuna modifica.'
    plan(manifest, {}, row)
    verify_archive(row, supplied, launcher, notify, cache)
    if action == 'verifica':
        return (f'Canale firmato verificato · revisione {manifest["revision"]}\n'
                f'OEX verificato · {row["size"]} byte · SHA-256 {row["sha256"]}\n'
                'Suite assente dal canale. Nessuna modifica.')
    notify('Conservo le voci firmate e verifico la revisione del CMR…')
    return advance(snapshot, row, action, describe)


def gui(launcher, supplied, cache):
    tk = cmr.tk
    root = tk.Tk()
    root.title('Horizon Store · Aggiornamenti Orion OS')
    root.configure(bg='#101b33')
    root.geometry('750x558')
    root.minsize(684, 530)
    frame = tk.Frame(root, bg='#101b33', padx=26, pady=21)
    frame.pack(fill='both', expand=True)
    def label(text, size=11, color='#d7e4f9', bold=False):
        obj = tk.Label(frame, text=text, anchor='w', justify='left', wraplength=637,
                       font=('Sans',size,'bold' if bold else 'normal'), fg=color, bg='#101b33')
        obj.pack(fill='x', pady=(0,8))
        return obj
    label('HORIZON  /  CMR  /  ORION OS 22', 10, '#8ee2ff', True)
    label('Orion Suite 0.2.2', 21, '#ffffff', True)
    label('Un OEX per Orion AI, Desktop, FileHub Pro, DocSuite e Shell.', 11)
    listing = tk.Frame(frame, bg='#1a2a46', padx=15, pady=9)
    listing.pack(fill='x', pady=(4,9))
    values = {}
    listing.columnconfigure(1, weight=1)
    for i, caption in enumerate(('Canale firmato', 'Kernel Shield', 'Orion Suite', 'Archivio OEX')):
        tk.Label(listing, text=caption, fg='#afc4e7', font=('Sans',10), bg='#1a2a46',
                 anchor='w').grid(row=i,column=0,sticky='w',pady=3,padx=(0,26))
        cell = tk.Label(listing, text='In verifica…', fg='#f3f6fe', font=('Sans',10,'bold'),
                        bg='#1a2a46', anchor='w')
        cell.grid(row=i,column=1,sticky='ew',pady=3)
        values[caption] = cell
    style = cmr.ttk.Style(root)
    style.theme_use('clam')
    style.configure('OTA.Horizontal.TProgressbar', troughcolor='#27395c', background='#65dcf4',
                    lightcolor='#65dcf4', darkcolor='#65dcf4', bordercolor='#27395c', thickness=3)
    bar = cmr.ttk.Progressbar(frame, mode='indeterminate', style='OTA.Horizontal.TProgressbar')
    bar.pack(fill='x', pady=(5,12))
    options = tk.Frame(frame, bg='#101b33')
    options.pack(side='bottom', fill='x', pady=(8,0))
    helptext = label('', 10)
    helptext.pack_forget()
    helptext.pack(side='bottom', fill='x', pady=(7,0))
    status = label('Preparazione del registro…', 11, '#92f0e2', True)
    events = queue.Queue()
    actions = []
    busy = False
    def open_export():
        revision = json.loads(disk(cmr.HOME/'releases.json'))['revision']
        folder = cmr.HOME/'orion-suite-0.2.2'/str(revision)
        if (folder/'horizon-updates.json').is_file():
            subprocess.Popen(['xdg-open', str(folder)], start_new_session=True)
        else:
            cmr.messagebox.showinfo('Horizon Store', 'Ripeti l’esportazione per la nuova revisione.', parent=root)
    reveal = tk.Button(frame, text='Mostra il file firmato', command=open_export, relief='flat', bd=0,
                       bg='#253859', fg='#edf6ff', padx=10, pady=5)


    def button(text, fn, primary=False):
        b = tk.Button(options, text=text, command=fn, relief='flat', bd=0, font=('Sans',10,'bold'),
                      bg='#93e7ff' if primary else '#253859', fg='#0d2347' if primary else '#edf6ff',
                      disabledforeground='#8395ab', padx=12, pady=10)
        b.pack(side='left', padx=(0,9))
        actions.append(b)

    def start(action):
        nonlocal busy
        if busy:
            return
        if action == 'pubblica' and not cmr.messagebox.askyesno(
                'Conferma pubblicazione',
                'Firmare e inviare Orion Suite 0.2.2 al canale di produzione? I PC configurati la riceveranno automaticamente.',
                parent=root):
            return
        busy = True
        reveal.pack_forget()
        for b in actions:
            b.configure(state='disabled')
        bar.configure(mode='indeterminate', value=0)
        bar.start(16)
        def run():
            try:
                def describe(manifest, row):
                    events.put(('rows', (manifest,row)))
                result = execute(launcher, supplied, action, lambda x: events.put(('info', x)), cache, describe)
                events.put(('ok', result))
            except Exception as exc:
                events.put(('error', str(exc)))
        threading.Thread(target=run, daemon=False).start()

    def poll():
        nonlocal busy
        while not events.empty():
            kind, text = events.get()
            if kind == 'rows':
                manifest, row = text
                active = {p['package']: p for p in manifest['packages']}
                ver = active[KERNEL]['version'] if KERNEL in active else 'assente'
                values['Canale firmato'].configure(text='Revisione ' + str(manifest['revision']))
                values['Kernel Shield'].configure(text=ver + '  ·  voce esistente' if KERNEL in active else ver)
                values['Orion Suite'].configure(text=row['version']+'  ·  '+row['arch']+'  ·  '+
                                                ('sul canale' if SUITE in active else 'da pubblicare'))
                values['Archivio OEX'].configure(text=row['url'].rsplit('/',1)[1])
                continue
            detail = text
            if len(text) > 218:
                text = textwrap.shorten(text.replace('\n',' '), width=156, placeholder='…')
            status.configure(text=text, fg='#ffccac' if kind == 'error' else '#92f0e2')
            if kind != 'info':
                busy = False
                bar.stop()
                bar.configure(mode='determinate', value=100 if kind=='ok' else 0)
                for b in actions:
                    b.configure(state='normal')
                if not (cmr.HOME/'signing.pem').is_file():
                    helptext.configure(text='Firma non disponibile su questo PC. Per inviare l’aggiornamento apri lo script sul PC con la chiave di produzione già configurata.')
                    for b in actions[:2]:
                        b.configure(state='disabled')
                elif not shutil.which('gcloud'):
                    helptext.configure(text='Usa «Firma ed esporta» per il CMS. Per l’invio diretto serve Google Cloud CLI con accesso al database.')
                    actions[0].configure(state='disabled')
                else:
                    helptext.configure(text='«Firma e pubblica» usa la chiave locale e l’account Google Cloud attivo. «Firma ed esporta» crea solo il file per il CMS.')
                if 'horizon-updates.json' in detail and shutil.which('xdg-open'):
                    reveal.pack(anchor='w', pady=2)
                if len(detail)>205:
                    show = cmr.messagebox.showinfo if kind=='ok' else cmr.messagebox.showerror
                    show('Horizon Store', detail, parent=root)
        root.after(100,poll)

    def open_cmr():
        subprocess.Popen(['/usr/bin/python3','-I','/usr/lib/horizon-store/repo_cmr.py'],start_new_session=True)
        root.destroy()

    button('Firma e pubblica', lambda: start('pubblica'), True)
    button('Firma ed esporta', lambda: start('esporta'))
    button('Verifica', lambda: start('verifica'))
    button('Apri CMR', open_cmr)
    root.protocol('WM_DELETE_WINDOW', lambda: None if busy else root.destroy())
    root.after(100, poll)
    start('prepara')
    root.mainloop()


def main():
    launcher = Path(sys.argv[1]).resolve()
    parser = argparse.ArgumentParser(prog=launcher.name, description='Gestisci Orion Suite tramite il registro JSON di Horizon.')
    group = parser.add_mutually_exclusive_group()
    for name, description in [('verifica','Solo lettura di canale e archivio'), ('prepara','Aggiorna solo i JSON locali del CMR'),
                              ('esporta','Firma ed esporta sul PC di pubblicazione'), ('pubblica','Firma e invia a Firebase con Google Cloud CLI')]:
        group.add_argument('--'+name, dest='action', action='store_const', const=name, help=description)
    parser.add_argument('archivio', nargs='?', type=Path, help='OEX locale facoltativo')
    args = parser.parse_args(sys.argv[2:])
    if args.action:
        print(execute(launcher, args.archivio, args.action))
    else:
        require(os.geteuid() != 0, 'Apri il CMR come utente normale.')
        with tempfile.TemporaryDirectory(prefix='orion-cmr-') as folder:
            gui(launcher, args.archivio, Path(folder))


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        raise SystemExit('Horizon Store · ' + str(exc)) from None
ORION_CMR
