#!/usr/bin/python3
"""Exercise the actual Horizon desktop CMR against a temporary signing identity, off-line."""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
OTA = ROOT / 'ota'


def refused(action):
    try:
        action()
    except ValueError:
        return
    raise AssertionError('Expected validation failure')


def test(args, work):
    sys.path.insert(0, str(args.store.resolve()))
    import repo_cmr as cmr
    import auto_update as au

    src = OTA / 'Apri-CMR-Orion.sh'
    code = src.read_text().split("<<'ORION_CMR'\n", 1)[1].rsplit('\nORION_CMR', 1)[0]
    mod = {'__name__': 'orion_cmr_test'}
    exec(compile(code, str(src), 'exec'), mod)
    row = mod['ROW']
    assert json.loads((OTA / 'orion-suite-ota.json').read_text()) == row
    html = (OTA / 'Horizon-Store-0.2.2.html').read_text()
    assert json.JSONDecoder().raw_decode(html.split('const row = ', 1)[1])[0] == row
    for field in ('package', 'url', 'name', 'sha256'):
        assert row[field] in (OTA / 'Campi-Horizon-Store.txt').read_text()
    suite = args.archives / mod['FILE']
    mod['archive'](suite)
    short = work / 'pointer.oex'
    short.write_text('Incomplete')
    refused(lambda: mod['archive'](short))

    cmr.HOME = work / 'publisher'
    cmr.HOME.mkdir(mode=0o700)
    repo = mod['REPO']
    base = mod['MIN_REVISION']
    kernel = dict(package='orion-kernel-shield-dirtywrap', version='1.1.3', arch='all',
                  name='Kernel Shield', icon='', url='https://example.invalid/kernel.oex',
                  size=2808, sha256='d' * 64, install_if_missing=True, show_in_bloom=False)
    signed = dict(schema=1, revision=base, expires=int(time.time())+86400, packages=[kernel])
    local = dict(repo=repo, revision=base//1000, packages=[kernel])
    key = cmr.HOME / 'signing.pem'
    cmr.create_key(key)
    public = cmr.pubkey(key)
    assert hashlib.sha256(public.encode()).hexdigest() != mod['PUBLIC_SHA']
    env = cmr.sign_manifest(signed, key)
    manifest, digest = au.verify_envelope(json.dumps(env).encode(), public, work)
    assert manifest == signed
    mod['live'] = lambda: (copy.deepcopy(manifest), digest, public)
    rows, rev = mod['plan'](manifest, local)
    assert rows == {kernel['package']: kernel} and rev == base
    assert mod['plan'](manifest, {})[1] == base
    assert mod['plan'](manifest, dict(local, revision=base+2))[1] == base+2
    refused(lambda: mod['plan'](manifest, dict(local, repo='https://example.invalid/other')))
    refused(lambda: mod['plan'](manifest, dict(local, packages=[dict(kernel, version='2')])))
    refused(lambda: mod['plan'](dict(manifest, packages=[]), {}))
    refused(lambda: mod['plan'](dict(manifest, packages=[kernel, row]), {}))
    refused(lambda: mod['plan'](dict(manifest, packages=[kernel, dict(row, version='5')]), {}))
    refused(lambda: mod['plan'](dict(manifest, packages=[kernel, dict(row, package='orion-doc')]), {}))
    db = cmr.HOME / 'releases.json'
    au.atomic_json(db, local, 0o600)
    before = db.read_bytes()
    target = work / 'export'
    target.mkdir()
    errors = []
    with patch.object(cmr.filedialog, 'askdirectory', return_value=str(target)), \
         patch.object(cmr.messagebox, 'showinfo'), patch.object(cmr.messagebox, 'showerror'):
        gui = mod['Precompiled']()
        gui.error = lambda err: errors.append(str(err))
        try:
            assert gui.prepare(suite)
            assert db.read_bytes() == before
            gui.export()
            assert 'Salva prima' in errors.pop()
            gui.missing.set(False)
            gui.save()
            assert 'Nuova app' in errors.pop() and db.read_bytes() == before
            gui.reset()
            mod['live'] = lambda: (manifest, 'altered', public)
            gui.save()
            assert 'canale è cambiato' in errors.pop()
            mod['live'] = lambda: (manifest, digest, public)
            db.write_bytes(before+b' ')
            gui.save()
            assert 'modificato altrove' in errors.pop()
            db.write_bytes(before)
            gui.save()
            assert not errors, errors
            assert (gui.backup/'releases.json').read_bytes() == before
            assert json.loads(db.read_text()) == dict(local, packages=[kernel, row], revision=base)
            private = cmr.HOME / 'test.pem'
            key.rename(private)
            gui.export()
            assert 'chiave di produzione' in errors.pop() and not list(target.iterdir())
            cmr.create_key(key)
            gui.export()
            assert 'chiave di produzione' in errors.pop() and not list(target.iterdir())
            private.replace(key)
            gui.export()
            assert not errors, errors
            new, new_hash = au.verify_envelope((target/'horizon-updates.json').read_bytes(), public, work)
            au.replay_check(new, new_hash, {'revision': base, 'hash': digest})
            assert new['revision'] == base+1 and new['packages'] == [kernel, row]
            assert json.loads(db.read_text())['revision'] == base+1
            assert len(list(target.glob('HorizonUpdateRepository_*.oex'))) == 1
            assert not list(target.rglob('*.pem'))
            print('PASS CMR · firma di prova, incremento revisione, Kernel Shield e singola suite')
            print('PASS CMR · backup, conflitti, metadati, duplicati e chiave errata o assente')
        finally:
            gui.root.destroy()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archives', type=Path)
    parser.add_argument('--store', type=Path, default=Path('/usr/lib/horizon-store'))
    with tempfile.TemporaryDirectory() as folder:
        test(parser.parse_args(), Path(folder))
