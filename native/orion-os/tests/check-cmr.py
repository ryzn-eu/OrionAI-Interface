#!/usr/bin/python3
"""Offline integration of the launcher, the official CMR, and a conditional Firebase double."""
import argparse
from contextlib import ExitStack
from copy import deepcopy
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import time
from unittest.mock import patch
import urllib.error
import urllib.request

OTA = Path(__file__).resolve().parents[1] / 'ota'


def refused(action, phrase=''):
    try:
        action()
    except Exception as exc:
        assert phrase in str(exc), (str(exc), phrase)
        return
    raise AssertionError('Expected validation failure')


def test(args, work):
    sys.path.insert(0, str(args.store.resolve()))
    import repo_cmr as cmr
    import auto_update as au

    src = OTA/'Apri-CMR-Orion.sh'
    code = src.read_text().split("<<'ORION_CMR'\n", 1)[1].rsplit('\nORION_CMR', 1)[0]
    mod = {'__name__': 'orion_cmr_test'}
    exec(compile(code, str(src), 'exec'), mod)
    seed = json.loads((OTA/'releases.json').read_text())
    row = mod['release'](src)
    assert json.loads((OTA/'orion-suite-ota.json').read_text()) == row
    html = (OTA/'Horizon-Store-0.2.2.html').read_text()
    assert json.JSONDecoder().raw_decode(html.split('const row = ',1)[1])[0] == row
    for field in ('package', 'url', 'name', 'sha256'):
        assert row[field] in (OTA/'Campi-Horizon-Store.txt').read_text()
    suite = args.archives / row['url'].rsplit('/',1)[1]
    short = work/'pointer.oex'
    short.write_text('Incomplete')
    refused(lambda: mod['verify_archive'](row, short, src, print), 'incompleto')
    (work/'releases.json').write_text('{}')
    refused(lambda: mod['release'](work/'test.sh'), 'registro')
    real_preview = json.loads((OTA/'anteprima/manifest-da-firmare.json').read_text())
    assert real_preview['packages'] == seed['packages']
    assert real_preview['revision'] == seed['revision'] + 1
    assert row['install_if_missing'] is True and row['show_in_bloom'] is False
    assert {p['package'] for p in seed['packages']} == {mod['KERNEL'], mod['SUITE']}
    print('PASS registro, anteprima, OEX e scheda del canale concordano')

    cmr.HOME = work/'publisher'
    cmr.HOME.mkdir(mode=0o700)
    repo, base = seed['repo'], seed['revision']
    kernel = seed['packages'][0]
    active = dict(schema=1, revision=base, expires=int(time.time())+86400, packages=[kernel])
    local = dict(repo=repo, revision=base//1000, packages=[kernel])
    key = cmr.HOME/'signing.pem'
    cmr.create_key(key)
    public = cmr.pubkey(key)
    assert hashlib.sha256(public.encode()).hexdigest() != mod['PUBLIC_SHA']
    env = cmr.sign_manifest(active, key)
    manifest, digest = au.verify_envelope(json.dumps(env).encode(), public, work)
    assert manifest == active
    registry, pending = mod['plan'](manifest, local, row)
    assert registry == seed and pending == dict(manifest, packages=seed['packages'], revision=base+1)
    assert mod['plan'](manifest, {}, row)[0] == seed
    assert mod['plan'](manifest, dict(local, revision=base+2), row)[1]['revision'] == base+3
    third = dict(kernel, package='fixture', name='Test', version='3')
    assert mod['plan'](dict(manifest, packages=[kernel, third]), local, row)[1]['packages']==[kernel,third,row]
    refused(lambda: mod['plan'](manifest, dict(local, repo='https://example.invalid/'), row), 'canale')
    refused(lambda: mod['plan'](manifest, dict(local, packages=[dict(kernel, version='2')]), row), 'locale')
    refused(lambda: mod['plan'](dict(manifest, packages=[]), {}, row), 'Kernel Shield')
    refused(lambda: mod['plan'](dict(manifest, packages=[kernel, row]), {}, row), 'già pubblicata')
    refused(lambda: mod['plan'](dict(manifest, packages=[kernel, dict(row, version='5')]), {}, row), 'differente')
    refused(lambda: mod['plan'](dict(manifest, packages=[kernel, dict(row, package='orion-doc')]), {}, row), 'singole')
    assert mod['already_live'](dict(manifest, packages=[kernel, row]), row)
    refused(lambda: mod['plan'](manifest, dict(local, packages=[kernel,kernel]), row), 'locale')

    db = cmr.HOME/'releases.json'
    au.atomic_json(db, local, 0o600)
    before = db.read_bytes()
    writes = []
    service = {'env':env,'tag':'orion-test-001','fail':0}
    class Reply(io.BytesIO):
        status = 200
        def __init__(self, value):
            super().__init__(json.dumps(value).encode())
            self.headers = {'ETag':service['tag']}

    class Offline:
        def open(self, request, timeout):
            assert request.full_url == repo and timeout<=40
            headers = dict((k.lower(), v) for k,v in request.header_items())
            if request.get_method() == 'GET':
                assert 'authorization' not in headers and headers['x-firebase-etag']=='true'
                return Reply(service['env'])
            assert request.get_method() == 'PUT'
            assert headers['if-match'] == service['tag']
            assert headers['authorization'] == 'Bearer test-only'
            msg = json.loads(request.data)
            assert set(msg)=={'signature','algorithm','payload'}
            assert b'PRIVATE KEY' not in request.data and b'test-only' not in request.data
            if service['fail']:
                raise urllib.error.HTTPError(repo, service['fail'], 'fixture', {}, io.BytesIO())
            data, _ = au.verify_envelope(request.data, public, work)
            old, old_hash = au.verify_envelope(json.dumps(service['env']).encode(), public, work)
            au.replay_check(data, 'changed', dict(revision=old['revision'],hash=old_hash))
            assert data['packages'] == [kernel,row] and data['expires']==old['expires']
            service.update(env=msg, tag='orion-test-002')
            writes.append(data)
            return Reply(msg)

    def cli(action):
        return mod['execute'](src, suite, action, lambda message:None)

    with ExitStack() as stack:
        stack.enter_context(patch.object(urllib.request, 'build_opener', return_value=Offline()))
        stack.enter_context(patch.object(au, 'trusted_config', return_value={'repo':repo,'public_pem':public}))
        refused(mod['live'], 'chiave pubblica')
        mod['PUBLIC_SHA']=hashlib.sha256(public.encode()).hexdigest()
        mod['BASE']=dict(revision=base,hash=digest)
        mod['google_access']=lambda: 'test-only'
        assert cli('verifica').startswith('Canale firmato') and db.read_bytes() == before
        assert 'aggiornato' in cli('prepara') and json.loads(db.read_text()) == seed
        assert db.stat().st_mode & 0o777 == 0o600
        assert next(cmr.HOME.glob('prima-di-orion-022-*/releases.json')).read_bytes() == before
        cli('prepara')
        assert len(list(cmr.HOME.glob('prima-di-orion-022-*')))==1 and not writes
        out = cmr.HOME/'orion-suite-0.2.2'
        assert json.loads((out/'manifest-da-firmare.json').read_text()) == pending
        if not args.headless:
            gui = cmr.Publisher()
            try:
                gui.root.update_idletasks()
                assert gui.vars['repo'].get() == repo and gui.state == seed
                assert gui.rows[row['package']] == row and gui.rows[kernel['package']] == kernel
                assert len(gui.tree.get_children()) == 2
                print('PASS profilo letto dal CMR originale, due righe e zero inserimenti manuali')
            finally:
                gui.root.destroy()

        old_snapshot=mod['live']()
        service['env']=cmr.sign_manifest(dict(active, revision=base+1, packages=[kernel,third]), key)
        refused(lambda: mod['advance'](old_snapshot, row, 'prepara'),'cambiato')
        service['env']=env
        refused(lambda: mod['store'](db, before, seed), 'cambiato')
        private = cmr.HOME/'test.pem'
        key.rename(private)
        refused(lambda: mod['advance'](old_snapshot, row, 'pubblica'), 'chiave di produzione')
        cmr.create_key(key)
        refused(lambda: mod['advance'](old_snapshot, row, 'pubblica'), 'chiave di produzione')
        private.replace(key)
        assert not writes and not list(out.rglob('horizon-updates.json'))
        assert 'Firma verificata' in cli('esporta')
        first = out/str(base+1)/'horizon-updates.json'
        check, first_hash = au.verify_envelope(first.read_bytes(), public, work)
        assert check == pending and first_hash != digest
        assert not writes and not list(out.rglob('*.pem'))
        assert json.loads(db.read_text())['revision'] == base+1
        with patch.dict(mod, {'google_access': lambda: (_ for _ in ()).throw(ValueError('Accesso mancante'))}):
            refused(lambda: mod['advance'](old_snapshot, row, 'pubblica'),'Accesso mancante')
        assert (out/str(base+2)/'horizon-updates.json').is_file()
        service['fail']=412
        refused(lambda: mod['advance'](old_snapshot, row, 'pubblica'),'Conflitto')
        service['fail']=403
        refused(lambda: mod['advance'](old_snapshot, row, 'pubblica'),'negato')
        service['fail']=0
        service['tag']='orion-test-003'
        refused(lambda: mod['publish'](old_snapshot, json.loads(first.read_text()), first_hash),'cambiato')
        assert not writes
        assert 'Pubblicazione verificata' in cli('pubblica')
        assert len(writes)==1 and writes[0]['revision']==base+5
        assert 'già sul canale' in cli('pubblica') and len(writes)==1
        service['env']=env
        refused(lambda: mod['advance'](old_snapshot, row, 'prepara'),'precedente')
    print('PASS firma temporanea, riserva della revisione, backup, rifiuto della chiave errata e delle modifiche concorrenti')
    print('PASS Firebase simulato, invio condizionale e rilettura, rifiuto 403/412, secondo avvio senza riscritture')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archives', type=Path)
    parser.add_argument('--store', type=Path, default=Path('/usr/lib/horizon-store'))
    parser.add_argument('--headless', action='store_true', help='Skip opening the original CMR window')
    with tempfile.TemporaryDirectory() as folder:
        test(parser.parse_args(), Path(folder))
