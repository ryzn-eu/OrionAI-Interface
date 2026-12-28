#!/bin/bash
# CMR originale di Horizon Store 1.6.10. Nessun caricamento, nessuna nuova chiave.
set -eu
exec /usr/bin/python3 -I - "$0" "$@" <<'ORION_CMR'
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import urllib.request

sys.path.insert(0, '/usr/lib/horizon-store')
try:
    import auto_update as au
    import repo_cmr as cmr
except ImportError as exc:
    raise SystemExit('Apri questo strumento sul PC amministrativo con Horizon Store 1.6.10 e il suo CMR.') from exc

REPO = 'https://auramusic-hrz-default-rtdb.europe-west1.firebasedatabase.app/horizonStore/v1/ota/manifest.json'
PUBLIC_SHA = 'd52de1916b6d7abf5610a06373671f5f11be5486334a20227e9fce155ed65fcc'
MIN_REVISION = 1797609028531
ROW = dict(package='orion-suite-ota', version='0.2.2', arch='amd64',
           name='Orion OS · Assistente e aggiornamento unificato',
           url='https://github.com/ryzn-eu/OrionAI-Interface/raw/e652bf80b7d323a9c81e66cd1f4481c05c864598/OrionSuite-OTA_0.2.2_amd64.oex',
           icon='', size=169851072,
           sha256='37890d0b0ca3260a3e0463f087255e05acfb1ba7c85f6e3229a7cf84a878ad4e',
           install_if_missing=True, show_in_bloom=False)
COMPONENTS = {'orion-ai', 'orion-doc', 'orion-shell', 'orion-desktop-environment', 'filehub-pro'}
FILE = ROW['url'].rsplit('/', 1)[1]


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def live():
    cfg = au.trusted_config()
    pub = cfg['public_pem']
    require(cfg['repo'] == REPO and hashlib.sha256(pub.encode()).hexdigest() == PUBLIC_SHA,
            'Canale o chiave pubblica diversi da quelli di Orion OS 22.')
    request = urllib.request.Request(REPO, headers={'Cache-Control': 'no-cache', 'Accept-Encoding': 'identity'})
    # This process is unprivileged. Respect the administrator's HTTPS proxy.
    client = urllib.request.build_opener(au.HTTPSOnly())
    with client.open(request, timeout=30) as response:
        au.https(response.geturl())
        raw = response.read(au.MAX_MANIFEST + 1)
    require(len(raw) <= au.MAX_MANIFEST, 'Manifest troppo grande.')
    with tempfile.TemporaryDirectory() as work:
        manifest, digest = au.verify_envelope(raw, pub, work)
    require(manifest['revision'] >= MIN_REVISION, 'Il server ha risposto con una revisione precedente.')
    return manifest, digest, pub


def archive(path):
    require(path.is_file() and path.stat().st_size == ROW['size'] and au.digest(path) == ROW['sha256'],
            'Seleziona il file originale ' + FILE + '. Dimensione o SHA-256 non corrispondenti.')
    row = cmr.archive_row(path, ROW['name'], ROW['url'], '', True, False)
    require(row == ROW, 'L’archivio selezionato ha metadati differenti.')


def plan(manifest, local):
    rows = {r['package']: r for r in manifest['packages']}
    require('orion-kernel-shield-dirtywrap' in rows, 'Il canale è cambiato. Verifica prima Kernel Shield.')
    require(not COMPONENTS.intersection(rows), 'Sono già presenti schede singole. Controlla prima il canale.')
    require(ROW['package'] not in rows, 'La suite è già presente sul canale. Controlla la versione nel CMS.')
    require(local.get('repo', '') in ('', REPO), 'Il tuo CMR gestisce un altro canale. Configurazione lasciata intatta.')
    for old in local.get('packages', []):
        ident = old['package']
        require(old == (ROW if ident == ROW['package'] else rows.get(ident)),
                'Esiste una modifica locale a ' + ident + '. Verificala nel CMR prima di continuare.')
    revision = max(manifest['revision'], int(local.get('revision', 0)))
    au.validate_payload(dict(schema=1, revision=revision+1, expires=int(time.time())+365*86400,
                             packages=[*rows.values(), ROW]))
    return rows, revision


def disk(path):
    return path.read_bytes() if path.exists() else None


class Precompiled(cmr.Publisher):
    """Use Horizon's native save and export paths, with a verified starting revision."""

    def prepare(self, path):
        self.root.title('Horizon CMR · Orion OS 0.2.2')
        width = min(1500, self.root.winfo_screenwidth() - 60)
        height = min(740, self.root.winfo_screenheight() - 90)
        self.root.geometry(f'{width}x{height}')
        self.status.set('Verifica del canale firmato e dell’archivio in corso…')
        self.root.update_idletasks()
        if path is None or not path.is_file():
            selected = cmr.filedialog.askopenfilename(parent=self.root, title='Seleziona ' + FILE,
                                                       filetypes=[('Orion Suite', '*.oex')])
            if not selected:
                return False
            path = Path(selected)
        archive(path)
        self.original = disk(self.db)
        if self.original is not None:
            require(json.loads(self.original) == self.state, 'Il CMR è cambiato. Chiudi le altre finestre e riprova.')
        self.path = path
        manifest, self.digest, self.pub = live()
        self.rows, self.state['revision'] = plan(manifest, self.state)
        self.active = dict(self.rows)
        self.vars['repo'].set(REPO)
        self.refresh()
        self.fill()
        self.status.set('Firma e archivio verificati. Premi «Salva app nel repo», poi «Esporta repo firmato + OEX configurazione».')
        return True

    def fill(self):
        self.archive = self.path
        self.vars['archive'].set(str(self.path))
        for key in ('name', 'package', 'version', 'url', 'icon'):
            self.vars[key].set(ROW[key])
        self.missing.set(True)
        self.show.set(False)

    def reset(self):
        self.tree.selection_remove(self.tree.selection())
        self.fill()

    def make_key(self):
        self.error('Usa la chiave di produzione esistente. Questo assistente non crea nuove chiavi.')

    def remove(self):
        self.error('Questa procedura conserva tutte le voci del canale. Usa il CMR normale per altre modifiche.')

    def check_form(self):
        require(self.vars['repo'].get() == REPO, 'Lascia invariato il canale originale.')
        require(self.archive == self.path and all(self.vars[k].get() == ROW[k] for k in ('name','package','version','url','icon'))
                and self.missing.get() and not self.show.get(),
                'Premi «Nuova app» per ripristinare i dati verificati della suite.')
        archive(self.path)

    def preflight(self):
        require(disk(self.db) == self.original, 'Il CMR è stato modificato altrove. Chiudi e riapri la procedura.')
        require(live()[1] == self.digest, 'Il canale è cambiato. Riapri la procedura per rileggere il manifest.')

    def persist(self):
        require(self.rows == {**self.active, ROW['package']: ROW} and self.vars['repo'].get() == REPO,
                'Le righe non corrispondono alla pubblicazione verificata.')
        require(disk(self.db) == self.original, 'Il registro locale è cambiato. Riapri la procedura.')
        if self.original is not None and not hasattr(self, 'backup'):
            self.backup = Path(tempfile.mkdtemp(prefix='prima-di-orion-022-', dir=self.db.parent))
            (self.backup/'releases.json').write_bytes(self.original)
        super().persist()
        self.original = disk(self.db)

    def save(self):
        try:
            self.check_form()
            self.preflight()
            super().save()
        except Exception as exc:
            self.error(exc)

    def export(self):
        try:
            require(self.rows.get(ROW['package']) == ROW and self.original is not None and
                    json.loads(self.original).get('packages') == list(self.rows.values()),
                    'Salva prima la scheda della suite nel repo locale.')
            require(self.vars['repo'].get() == REPO and self.rows == {**self.active, ROW['package']: ROW},
                    'Controlla il canale e le righe prima di esportare.')
            archive(self.path)
            self.preflight()
            require(self.key.is_file() and cmr.pubkey(self.key) == self.pub,
                    'Usa il PC con la chiave di produzione già riconosciuta dal canale. Non crearne una nuova.')
            # dpkg-deb requires an accessible DEBIAN directory even under umask 077.
            # CMR uses 0600 for the local registry. Only the public export is 0644.
            mask = os.umask(0o022)
            try:
                super().export()
            finally:
                os.umask(mask)
        except Exception as exc:
            self.error(exc)


def main():
    launcher = Path(sys.argv[1]).resolve()
    parser = argparse.ArgumentParser(prog=launcher.name, description='Precompila il CMR con una sola scheda Horizon.')
    parser.add_argument('--verifica', action='store_true', help='Verifica canale e archivio senza modificare il CMR')
    parser.add_argument('archivio', nargs='?', type=Path)
    args = parser.parse_args(sys.argv[2:])
    path = args.archivio or launcher.with_name(FILE)
    if args.verifica:
        archive(path)
        manifest, _, _ = live()
        print('Firma del canale verificata · revisione', manifest['revision'])
        print('OEX verificato ·', ROW['size'], 'byte · SHA-256', ROW['sha256'])
        print('Voci pubblicate:', ', '.join(r['package']+' '+r['version'] for r in manifest['packages']))
        return
    require(os.geteuid() != 0, 'Apri il CMR come utente normale.')
    app = Precompiled()
    try:
        if app.prepare(path):
            app.root.mainloop()
        else:
            app.root.destroy()
    except Exception as exc:
        app.error(exc)
        app.root.destroy()
        raise SystemExit(1)


if __name__ == '__main__':
    main()
ORION_CMR
