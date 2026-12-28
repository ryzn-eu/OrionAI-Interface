"""Bloom provenance for a distribution snapshot (presentation, not an access boundary).
System installers register only the explicitly installed package after success.
User-mode Orion installers register only their resulting launchers.
"""
import fcntl,json,os,re,subprocess,tempfile
from pathlib import Path
ID=re.compile(r'[A-Za-z0-9][A-Za-z0-9_.+@-]{0,240}\.desktop\Z')
PKG=re.compile(r'[a-z0-9][a-z0-9+.-]+(?::(?:amd64|i386|all))?\Z')
POLICY=Path('/usr/share/orion-release/bloom-policy.json')
SYSTEM=Path('/var/lib/orion-release/bloom-approved.json')

def user_state():
    return Path(os.environ.get('XDG_STATE_HOME') or Path.home()/'.local/state')/'orion-release/bloom-approved.json'

def read(path):
    try:
        v=json.loads(Path(path).read_text());return {i.casefold() for i in v if isinstance(i,str) and ID.fullmatch(i)} if isinstance(v,list) else set()
    except (OSError,ValueError,TypeError):return set()

def allowed_ids(policy=None,system=None,user=None):
    policy=POLICY if policy is None else Path(policy)
    if not policy.is_file():return None # developer workstation, not a released image
    return read(policy)|read(SYSTEM if system is None else system)|read(user_state() if user is None else user)

def allowed(ident):
    ids=allowed_ids();return ids is None or str(ident).casefold() in ids

def filter_rows(rows):
    ids=allowed_ids()
    return rows if ids is None else {k:v for k,v in rows.items() if k.casefold() in ids}

def add(path,ids):
    path=Path(path);ids={i.casefold() for i in ids if isinstance(i,str) and ID.fullmatch(i)}
    if not ids:return []
    path.parent.mkdir(parents=True,exist_ok=True)
    fd=os.open(path.with_suffix('.lock'),os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
    try:
        fcntl.flock(fd,fcntl.LOCK_EX);all_ids=sorted(read(path)|ids)
        n,tmp=tempfile.mkstemp(prefix='.bloom-',dir=path.parent)
        try:
            with os.fdopen(n,'w') as f:json.dump(all_ids,f);f.write('\n');f.flush();os.fsync(f.fileno())
            os.chmod(tmp,0o644);os.replace(tmp,path)
        finally:Path(tmp).unlink(missing_ok=True)
    finally:os.close(fd)
    return sorted(ids)

def package_ids(paths,root=Path('/')):
    found=[]
    for raw in paths:
        for prefix in ('/usr/share/applications/','/usr/local/share/applications/'):
            if not raw.startswith(prefix):continue
            rel=raw[len(prefix):];ident=rel.replace('/','-');p=root/raw.lstrip('/')
            if '..' in Path(rel).parts or not ID.fullmatch(ident) or not p.is_file():continue
            found.append(ident)
    return sorted(set(found))

def register_package(package):
    if os.geteuid()!=0 or not PKG.fullmatch(package):raise ValueError('Pacchetto o privilegi non validi')
    if not POLICY.is_file():return []
    status=subprocess.check_output(['/usr/bin/dpkg-query','-W','-f=${db:Status-Status}',package],text=True)
    if status!='installed':raise RuntimeError('Pacchetto non installato')
    ids=package_ids(subprocess.check_output(['/usr/bin/dpkg-query','-L',package],text=True).splitlines())
    add(SYSTEM,ids)
    if ids and Path('/usr/bin/orion-menu-show').is_file():
        subprocess.run(['/usr/bin/orion-menu-show',*ids],check=True)
    return ids

def register_user(paths):
    if os.geteuid()==0 or not POLICY.is_file():return []
    base=(Path(os.environ.get('XDG_DATA_HOME') or Path.home()/'.local/share')/'applications').resolve();ids=[]
    for raw in paths:
        p=Path(raw)
        if not p.is_absolute():p=base/p
        if p.is_symlink() or not p.is_file() or not p.resolve().is_relative_to(base):continue
        ids.append(str(p.resolve().relative_to(base)).replace('/','-'))
    return add(user_state(),ids)

if __name__=='__main__':
    import sys
    if len(sys.argv)==3 and sys.argv[1]=='--package':register_package(sys.argv[2])
    elif len(sys.argv)>2 and sys.argv[1]=='--user':register_user(sys.argv[2:])
    else:sys.exit('Uso: release_access.py --package PKG | --user LAUNCHER.desktop ...')
