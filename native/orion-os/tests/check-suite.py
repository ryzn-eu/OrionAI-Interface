#!/usr/bin/python3
"""Check embedded packages and exercise the real planning code without installing anything."""
import argparse
import importlib.util
import json
from pathlib import Path
import subprocess as sp
import sys
import tempfile
from unittest.mock import patch

SRC = Path(__file__).resolve().parents[1]
OTA = SRC/'ota'


def test(options, work):
    sys.path.insert(0, str(options.store.resolve()))
    import auto_update as au
    import repo_cmr as cmr

    au.ENV = dict(au.ENV, HOME=str(work))

    def archive(row):
        path = options.archives/row['url'].rsplit('/', 1)[-1]
        assert cmr.archive_row(path, row['name'], row['url'], row['icon'],
                               row['install_if_missing'], row['show_in_bloom']) == row
        return path

    suite = archive(json.loads((OTA/'orion-suite-ota.json').read_text()))
    root = work/'suite'
    sp.run(['dpkg-deb', '-R', suite, root], check=True)
    sp.run(['md5sum', '--check', '--quiet', 'DEBIAN/md5sums'], cwd=root, check=True)
    lib = root/'usr/lib/orion-suite-ota'
    assert (lib/'apply.py').read_bytes() == (SRC/'suite/usr/lib/orion-suite-ota/apply.py').read_bytes()
    for part in ('DEBIAN/postinst', 'DEBIAN/postrm', 'usr/lib/systemd/system/orion-suite-ota.service'):
        assert (root/part).read_bytes() == (SRC/'suite'/part).read_bytes()
    spec = importlib.util.spec_from_file_location('orion_suite', lib/'apply.py')
    app = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(app)
    rows = json.loads((lib/'index.json').read_text())
    versions = {r['package']: r['version'] for r in rows}
    assert set(versions) == app.APPS and len(rows) == 5
    for r in rows:
        meta = json.loads((OTA/'manutenzione'/(r['package']+'.json')).read_text())
        assert all(meta.get(k) == v for k,v in r.items())
        actual = archive(meta)
        assert au.digest(lib/(r['package']+'.deb')) == au.digest(actual) == r['sha256']
        assert r['install_if_missing'] == r['show_in_bloom'] == (r['package'] == 'orion-ai')
    print('PASS 5 originali, OEX, metadati CMR, hash e sorgenti del servizio identici')

    # Only the ownership check and OS side effects are replaced in these test directories.
    app.ROOT = lib
    app.STATE = work
    app.trusted = lambda path: path
    commands = []
    installed = dict(versions)

    def simulate(argv, **kwargs):
        args = [str(x) for x in argv]
        if args[0] == '/usr/bin/python3':
            return sp.CompletedProcess(args, 0)
        assert args[0] == '/usr/bin/apt-get'
        commands.append(args)
        if 'install' in args:
            assert '--no-remove' in args and '--no-install-recommends' in args
            if '-s' not in args:
                for name in args[args.index('--')+1:]:
                    installed[Path(name).stem] = versions[Path(name).stem]
        return sp.CompletedProcess(args, 0)

    def exercise(holds='', block=False, fail_first=False):
        status = {'packages': {}}
        commands.clear()
        real_output = au.output
        real_run = au.run

        def output(cmd):
            if cmd[0] == '/usr/bin/apt-mark':
                return holds
            return real_output(cmd)

        def run(cmd, **kwargs):
            if cmd[0] not in ('/usr/bin/apt-get','/usr/bin/python3'):
                return real_run(cmd, **kwargs)
            if fail_first and not commands and '-s' in cmd:
                commands.append([str(x) for x in cmd])
                return sp.CompletedProcess(cmd, 100)
            return simulate(cmd, **kwargs)

        def guard(path, row):
            if block and row['package'] == 'orion-desktop-environment':
                raise ValueError('Snapshot guard test')

        with patch.object(au, 'output', output), patch.object(au, 'run', run), \
             patch.object(au, 'audit', lambda: None), patch.object(au, 'installed_version', installed.get), \
             patch.object(au, 'desktop_guard', guard):
            app.update(status)
        return status

    assert exercise()['state'] == 'complete' and not commands
    installed.clear()
    r = exercise()
    assert installed == {'orion-ai': '0.2.2'} and len(commands) == 2
    assert sum(a['state']=='not_requested' for a in r['packages'].values()) == 4
    installed.update({'orion-shell':'2.0.0','orion-doc':'1.0.1','filehub-pro':'1.0.12',
                      'orion-desktop-environment':'1.0.54+native1'})
    r = exercise('orion-doc:amd64\nfilehub-pro:all\norion-shell:i386', block=True)
    assert r['state']=='partial' and not commands
    assert r['packages']['orion-shell']['state']=='current'
    assert r['packages']['orion-doc']['state']==r['packages']['filehub-pro']['state']=='held'
    assert r['packages']['orion-desktop-environment']['state']=='protected'
    assert exercise(fail_first=True)['state']=='complete'
    assert len(commands)==4 and 'update' in commands[1] and '-s' in commands[2] and '-s' not in commands[3]
    assert installed['orion-shell']=='2.0.0'
    assert sum('install' in cmd and '-s' not in cmd for cmd in commands) == 1
    print('PASS seconde esecuzioni, app assenti, versioni superiori, hold, Snapshot e indici APT')
    with (lib/'orion-doc.deb').open('r+b') as out:
        out.write(b'BAD')
    try:
        exercise()
    except ValueError as exc:
        assert 'Archivio alterato' in str(exc) and not commands
    else:
        raise AssertionError('Modified archive not detected')
    print('PASS contenuto alterato bloccato prima della transazione')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archives', type=Path)
    parser.add_argument('--store', type=Path, default=Path('/usr/lib/horizon-store'))
    with tempfile.TemporaryDirectory() as tmp:
        test(parser.parse_args(), Path(tmp))
