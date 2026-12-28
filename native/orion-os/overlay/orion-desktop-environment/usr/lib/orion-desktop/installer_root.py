#!/usr/bin/python3
"""Root-only helper: receive confirmed package bytes on stdin, not an arbitrary path."""
import hashlib,hmac,os,re,subprocess,sys,tempfile
from pathlib import Path
MAX_SIZE=8*1024**3

def receive(stream,target,expected):
    if not re.fullmatch(r'[0-9a-f]{64}',expected):raise ValueError('Impronta SHA-256 non valida.')
    h=hashlib.sha256();n=0
    with target.open('xb') as f:
        while chunk:=stream.read(1024*1024):
            n+=len(chunk)
            if n>MAX_SIZE:raise ValueError('Pacchetto troppo grande.')
            h.update(chunk);f.write(chunk)
    if not hmac.compare_digest(h.hexdigest(),expected):raise ValueError('Il pacchetto è cambiato dopo la conferma.')
    target.chmod(0o644)

def main():
    if os.geteuid()!=0:raise ValueError('Autorizzazione amministrativa richiesta.')
    if len(sys.argv)==3 and sys.argv[1]=='--remove':
        # The installed helper and module are owned by root; isolated Python never imports user modules.
        sys.path.insert(0,str(Path(__file__).resolve().parent))
        from package_remove import removal_plan
        pkg,version,plan=removal_plan(sys.argv[2])
        print(plan,flush=True)
        env={'PATH':'/usr/sbin:/usr/bin:/sbin:/bin','HOME':'/root','LANG':'C.UTF-8','LC_ALL':'C','DEBIAN_FRONTEND':'noninteractive'}
        # APT validates the dependency plan; dpkg removes exactly the confirmed
        # package, without ever scheduling a second package or forcing dependencies.
        return subprocess.call(['/usr/bin/dpkg','--remove',pkg],stdin=subprocess.DEVNULL,env=env,cwd='/')
    if len(sys.argv)!=2:raise ValueError('Argomenti non validi.')
    # Only the confirmed archive is passed to APT; no user-controlled flags or shell.
    with tempfile.TemporaryDirectory(prefix='orion-install-',dir='/var/tmp') as d:
        path=Path(d)/'package.deb';receive(sys.stdin.buffer,path,sys.argv[1]);os.chmod(d,0o755)
        env={'PATH':'/usr/sbin:/usr/bin:/sbin:/bin','HOME':'/root','LANG':'C.UTF-8','LC_ALL':'C.UTF-8','DEBIAN_FRONTEND':'noninteractive','APT_LISTCHANGES_FRONTEND':'none','NEEDRESTART_MODE':'l'}
        print('Pacchetto verificato. Risoluzione dipendenze e installazione…',flush=True)
        rc=subprocess.call(['/usr/bin/apt-get','-y','--no-remove','-o','Dpkg::Use-Pty=0','-o','DPkg::Lock::Timeout=30','-o','Dpkg::Options::=--force-confdef','-o','Dpkg::Options::=--force-confold','install',str(path)],stdin=subprocess.DEVNULL,env=env,cwd='/')
        # ORION_SNAPSHOT_NATIVE_V1
        if rc==0:
            try:
                pkg=subprocess.check_output(['/usr/bin/dpkg-deb','-f',str(path),'Package'],text=True).strip()
                subprocess.run(['/usr/bin/python3','-I','/usr/lib/orion-desktop/release_access.py','--package',pkg],check=True)
            except Exception as e:print("Bloom: registrazione non riuscita: "+str(e),file=sys.stderr,flush=True)
        return rc
if __name__=='__main__':
    try:sys.exit(main())
    except Exception as e:print('Orion Installer:',str(e),file=sys.stderr,flush=True);sys.exit(1)
