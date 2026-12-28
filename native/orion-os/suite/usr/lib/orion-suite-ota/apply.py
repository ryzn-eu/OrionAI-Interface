"""One deferred APT transaction. Only consume the root-owned, embedded release."""
import fcntl
import json
import os
from pathlib import Path
import subprocess
import sys
import time

sys.path.insert(0, '/usr/lib/horizon-store')
import auto_update as au

ROOT = Path('/usr/lib/orion-suite-ota')
STATE = Path('/var/lib/orion-suite-ota')
PENDING = STATE / 'pending'
APPS = {'orion-ai', 'orion-desktop-environment', 'filehub-pro', 'orion-doc', 'orion-shell'}
FLAGS = ['--assume-yes', '--no-remove', '--no-install-recommends',
         '-o', 'Dpkg::Use-Pty=0', '-o', 'DPkg::Lock::Timeout=180',
         '-o', 'Dpkg::Options::=--force-confdef', '-o', 'Dpkg::Options::=--force-confold']


def trusted(file):
    s = file.lstat()
    if s.st_uid or s.st_mode & 0o022 or file.is_symlink() or not file.is_file():
        raise ValueError(f'File non amministrativo: {file}')
    return file


def update(status):
    au.audit()
    rows = json.loads(trusted(ROOT / 'index.json').read_text())
    if len(rows) != len(APPS) or {r['package'] for r in rows} != APPS:
        raise ValueError('Elenco applicazioni incompleto')
    held = {n.split(':', 1)[0] for n in au.output(['/usr/bin/apt-mark', 'showhold']).split()
            if ':' not in n or n.endswith((':amd64', ':all'))}
    planned = []
    blocked = False
    for row in rows:
        package = row['package']
        archive = trusted(ROOT / (package + '.deb'))
        if (archive.stat().st_size != row['size'] or au.digest(archive) != row['sha256']
                or au.metadata(archive) != {'Package': package, 'Version': row['version'],
                                            'Architecture': row['arch']}):
            raise ValueError('Archivio alterato: ' + package)
        current = au.installed_version(package)
        result = {'previous': current, 'target': row['version']}
        status['packages'][package] = result
        if not au.needs_update(row, current):
            result['state'] = 'current' if current else 'not_requested'
            continue
        if package in held:
            result['state'] = 'held'
            blocked = True
            continue
        try:
            au.desktop_guard(archive, row)
        except ValueError as err:
            if package != 'orion-desktop-environment':
                raise
            result.update(state='protected', reason=str(err))
            blocked = True
            continue
        result['state'] = 'pending'
        planned.append((row, archive))
    if planned:
        status['state'] = 'installing'
        au.atomic_json(STATE / 'status.json', status)
        args = [*FLAGS, 'install', '--', *(path for row, path in planned)]
        apt = '/usr/bin/apt-get'
        sim = au.run([apt, '-s', *args], timeout=180)
        # A stale APT index may resolve a version whose .deb has left the mirror.
        # Refresh before retrying such a download, never retry a running dpkg.
        if sim.returncode or (STATE / 'refresh-index').exists():
            au.run([apt, '-o', 'Acquire::Retries=2', '-o', 'APT::Update::Error-Mode=any',
                    'update'], check=True, timeout=300)
            au.run([apt, '-s', *args], check=True, timeout=180)
            (STATE / 'refresh-index').unlink(missing_ok=True)
        try:
            au.run([apt, *args], check=True, stdin=subprocess.DEVNULL)
        except subprocess.CalledProcessError:
            au.audit()
            (STATE / 'refresh-index').touch(mode=0o600)
            raise
        au.audit()
        for row, path in planned:
            name = row['package']
            version = au.installed_version(name)
            if version != row['version']:
                raise RuntimeError('Versione non confermata: ' + name)
            status['packages'][name]['state'] = 'installed'
    helper = Path('/usr/lib/orion-desktop/release_access.py')
    if helper.is_file() and status['packages']['orion-ai']['state'] in ('installed','current'):
        au.run(['/usr/bin/python3', '-I', trusted(helper), '--package', 'orion-ai'],
               check=True, timeout=90)
    status['state'] = 'partial' if blocked else 'complete'


def main():
    if os.geteuid():
        raise PermissionError('Servizio di sistema richiesto')
    if not PENDING.exists():
        return
    au.STATE.mkdir(mode=0o755, parents=True, exist_ok=True)
    fd = os.open(au.STATE / 'run.lock', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'r+') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not PENDING.exists():
            return
        status = {'started_at': int(time.time()), 'state': 'checking', 'packages': {}}
        try:
            update(status)
        except Exception as err:
            status.update(state='error', error=str(err)[:500])
            raise
        finally:
            status['finished_at'] = int(time.time())
            au.atomic_json(STATE / 'status.json', status)
            print(json.dumps(status), flush=True)
        (STATE / 'refresh-index').unlink(missing_ok=True)
        PENDING.unlink(missing_ok=True)


if __name__ == '__main__':
    main()
