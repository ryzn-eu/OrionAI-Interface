#!/usr/bin/env python3
import os, sys, json, pathlib, shutil, subprocess, mimetypes, time, secrets, threading, tempfile, urllib.parse, zipfile, stat, re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from devices import Devices, block_devices, local_mounts, merge_devices
import transfers
import network
NETWORK=network.Discovery()
import logging
from logging.handlers import RotatingFileHandler
DEVICES=None
try:
 import horizon_account as horizon
except ImportError:
 horizon=None

P=pathlib.Path; HOME=P.home(); BASE=P(__file__).resolve().parent; TOKEN=secrets.token_urlsafe(24)
CONFIG=P(os.environ.get('XDG_CONFIG_HOME',HOME/'.config'))/'filehub-pro'; CONFIG.mkdir(parents=True,exist_ok=True)
DB=CONFIG/'state.json'; LOCK=threading.RLock()
LOG=logging.getLogger('filehub-pro'); LOG.setLevel(logging.INFO)
try:
 logdir=P(os.environ.get('XDG_STATE_HOME') or HOME/'.local/state')/'filehub-pro'; logdir.mkdir(mode=0o700,parents=True,exist_ok=True)
 logpath=logdir/'devices.log'
 fd=os.open(logpath,os.O_WRONLY|os.O_CREAT|os.O_APPEND|os.O_NOFOLLOW,0o600); os.close(fd); logpath.chmod(0o600)
 handler=RotatingFileHandler(logpath,maxBytes=512*1024,backupCount=2); handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(message)s')); LOG.addHandler(handler)
except OSError: LOG.addHandler(logging.StreamHandler())
try: state=json.loads(DB.read_text())
except (OSError,ValueError): state={}
state.setdefault('favorites',[]); state.setdefault('recent',[]); state.setdefault('meta',{}); state.setdefault('workspaces',[])
def save():
 with LOCK:
  tmp=DB.with_suffix('.tmp'); tmp.write_text(json.dumps(state,ensure_ascii=False)); os.replace(tmp,DB)
def path(s): return P(os.path.abspath(os.path.expanduser(str(s))))
def name(s):
 if not s or s in ('.','..') or '/' in s or '\x00' in s: raise ValueError('Nome non valido')
 return s
def unique(p):
 if p.exists() or p.is_symlink(): raise ValueError('Esiste già: '+p.name)
 return p
def item(p):
 try:
  st=p.stat(); d=stat.S_ISDIR(st.st_mode); mime='inode/directory' if d else (mimetypes.guess_type(p.name)[0] or 'application/octet-stream')
  return dict(name=p.name or '/',path=str(p),dir=d,size=st.st_size,modified=st.st_mtime,mime=mime,link=p.is_symlink(),meta=state['meta'].get(str(p),{}))
 except OSError: return dict(name=p.name,path=str(p),dir=False,size=0,modified=0,mime='application/octet-stream',link=p.is_symlink(),meta={})
def xdg(k, fallback):
 try:
  s=subprocess.check_output(['xdg-user-dir',k],text=True,stderr=subprocess.DEVNULL).strip(); return s if s and s!=str(HOME) else str(HOME/fallback)
 except Exception: return str(HOME/fallback)
def storage(p):
 # MTP/AFC/PTP do not necessarily implement statvfs; never delay browsing for capacity.
 if transfers.is_remote_path(p): return dict(total=0,used=0,free=0)
 try:
  t,u,f=shutil.disk_usage(p); return dict(total=t,used=u,free=f)
 except OSError: return dict(total=0,used=0,free=0)
def mounts():
 roots=[dict(id='home',path=str(HOME),name='Home',kind='local',mounted=True,can_mount=False,can_unmount=False,**storage(HOME)),dict(id='root',path='/',name='File system',kind='local',mounted=True,can_mount=False,can_unmount=False,**storage('/'))]
 ds=DEVICES.list() if DEVICES else merge_devices(block_devices(),local_mounts(HOME))
 # Avoid probing remote storage on every poll; the current folder still reports actual usage.
 for d in ds:
  d.update(storage(d['path']) if d['path'] and d['kind'] not in ('phone','network') else dict(total=0,used=0,free=0))
 return roots+ds
def run_cmd(args):
 r=subprocess.run(args,capture_output=True,text=True,timeout=60)
 if r.returncode: raise ValueError(r.stderr.strip() or r.stdout.strip() or 'Operazione non riuscita')
def trash_dir(): return P(os.environ.get('XDG_DATA_HOME',HOME/'.local/share'))/'Trash'/'files'
def listing(p,hidden=False):
 return [item(x) for x in p.iterdir() if hidden or not x.name.startswith('.')]
def search(p,q,hidden):
 out=[]; count=0; deadline=time.monotonic()+6; q=q.casefold()
 for r,ds,fs in os.walk(p,followlinks=False):
  if not hidden: ds[:]=[d for d in ds if not d.startswith('.')]; fs=[f for f in fs if not f.startswith('.')]
  for n in ds+fs:
   count+=1
   if q in n.casefold(): out.append(item(P(r)/n))
   if len(out)>=500 or count>=150000 or time.monotonic()>deadline: return out,True
 return out,False
def remember(p):
 with LOCK:
  state['recent']=[str(p)]+[v for v in state['recent'] if v!=str(p)]; state['recent']=state['recent'][:80]; save()
ARCHIVE_SUFFIXES=('.zip','.rar','.ocr','.7z','.tar','.tgz','.tbz','.tbz2','.txz','.gz','.bz2','.xz','.zst','.iso','.cab','.cpio','.ar','.rpm','.jar','.war','.lha','.lzh','.xar','.a','.cbz','.cbr','.cb7','.001','.z','.lzma','.lz4')
JOBS={}
def archive(p):return p.is_file() and p.name.lower().endswith(ARCHIVE_SUFFIXES)
def launch_archive(mode,paths):
 if not paths or any(not p.exists() for p in paths):raise ValueError('Selezione non valida')
 if os.access('/usr/bin/orion-archive',os.X_OK):
  command=['/usr/bin/orion-archive',mode,'--']
 elif os.access('/usr/bin/file-roller',os.X_OK):
  command=['/usr/bin/file-roller','--add' if mode=='compress' else '--extract','--']
 else:raise ValueError('Installa Orion Archive o Gestore di archivi.')
 # Reap finished jobs and do not keep unbounded process references.
 for k,v in list(JOBS.items()):
  if v.poll() is not None and len(JOBS)>32:JOBS.pop(k,None)
 if len(JOBS)>=100:raise ValueError('Troppe operazioni in corso')
 ident=secrets.token_urlsafe(16);JOBS[ident]=subprocess.Popen(command+[str(p) for p in paths],start_new_session=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL);return {'job':ident}
def api(a):
 op=a.get('op'); p=path(a.get('path',HOME)); ps=[path(s) for s in a.get('paths',[])]; hidden=bool(a.get('hidden'))
 if op=='assistant':
  try:from orion_assist import show
  except ImportError:raise ValueError('Orion AI non è disponibile. Controlla gli aggiornamenti in Horizon Store.') from None
  if len(ps)>6:raise ValueError('Seleziona al massimo sei elementi.')
  show('FileHub Pro',paths=ps or [p],toggle=bool(a.get('toggle',True)))
  return {'ok':True}
 if op=='horizon-account':
  if not horizon or not horizon.open_account(bool(a.get('backup'))):raise ValueError('Horizon ID non installato')
  return {'ok':True}
 if op=='network-discover': return NETWORK.snapshot(bool(a.get('force')))
 if op=='network-connect':
  if not DEVICES: raise ValueError('Servizio dispositivi non inizializzato')
  result=network.access(DEVICES,a.get('uri',''))
  return result
 if op=='transfer-status': return dict(transfers.STATUS)
 if op=='account-status':return {'account':horizon.current() if horizon else {}}
 if op=='archive-job':
  job=JOBS.get(a.get('job'));return {'done':job is None or job.poll() is not None}
 if op=='archive-compress':return launch_archive('compress',ps)
 if op=='archive-extract':
  if not (archive(p) or p.name.lower().endswith(('.deb','.oex','.apk'))):raise ValueError('Seleziona un archivio')
  return launch_archive('extract',[p])
 if op=='reveal-result':
  received=[str(x) for x in a.get('selected',[])]
  LOG.info('REVEAL expected=%r selected=%r',INITIAL_SELECTION,received)
  return {'ok':True}
 if op=='init': return dict(account=horizon.current() if horizon else {},home=str(HOME),dirs={k:xdg(k,v) for k,v in [('DESKTOP','Desktop'),('DOWNLOAD','Downloads'),('DOCUMENTS','Documents'),('PICTURES','Pictures'),('MUSIC','Music'),('VIDEOS','Videos')]},state=state,drives=mounts(),initial=INITIAL,initial_selection=INITIAL_SELECTION)
 if op=='list': return dict(items=listing(p,hidden),storage=storage(p),path=str(p))
 if op=='virtual':
  k=a['kind']; arr=[]
  if k=='trash': arr=listing(trash_dir(),True) if trash_dir().exists() else []
  elif k in ('favorites','recent','workspaces'): arr=[item(path(x)) for x in state[k] if path(x).exists() or path(x).is_symlink()]
  return dict(items=arr,storage=storage(HOME))
 if op=='search':
  arr,limited=search(p,a.get('query',''),hidden); return dict(items=arr,limited=limited)
 if op=='open':
  if not p.exists(): raise ValueError('File non disponibile')
  # Orion VM handles ISO double-click; explicit Extract still uses Orion Archive.
  if p.is_file() and p.suffix.lower()=='.iso' and os.access('/usr/bin/orion-vm',os.X_OK):
   subprocess.Popen(['/usr/bin/orion-vm',str(p)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True); remember(p);return {'ok':True,'state':state}
  if archive(p):
   remember(p);return {**launch_archive('open',[p]),'state':state}
  subprocess.Popen(['xdg-open',str(p)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True); remember(p)
 elif op=='mkdir': transfers.create_dir(unique(p/name(a['name'])))
 elif op=='newfile': transfers.create_empty(unique(p/name(a['name'])))
 elif op=='rename':
  d=unique(p.with_name(name(a['name']))); f=transfers.remote_file(p)
  if f is None: p.rename(d)
  else: f.set_display_name(d.name,None)
  with LOCK:
   for k in ('recent','favorites','workspaces'): state[k]=[str(d) if v==str(p) else v for v in state[k]]
   if str(p) in state['meta']: state['meta'][str(d)]=state['meta'].pop(str(p))
   save()
 elif op in ('copy','move','duplicate'):
  jobs=[]
  for src in ps:
   dst=(src.with_name(src.stem+' - copia'+src.suffix) if op=='duplicate' else p/src.name)
   unique(dst)
   if src.is_dir() and not src.is_symlink() and (src.resolve()==dst.resolve() or src.resolve() in dst.resolve().parents): raise ValueError('Destinazione interna alla cartella di origine')
   jobs.append((src,dst))
  if len({str(d) for s,d in jobs})!=len(jobs): raise ValueError('Nomi duplicati nella destinazione')
  result=transfers.transfer(jobs,move=op=='move')
  return {'ok':True,'state':state,**result}
 elif op=='trash':
  for src in ps: run_cmd(['gio','trash',str(src)])
 elif op=='empty-trash':
  if transfers.STATUS['active']: raise ValueError('Attendi la fine del trasferimento')
  if a.get('confirmed') is not True: raise ValueError('Conferma obbligatoria')
  run_cmd(['gio','trash','--empty'])
  if trash_dir().exists() and any(trash_dir().iterdir()): raise ValueError('Alcuni elementi sono ancora nel cestino: controlla i permessi')
 elif op=='restore':
  for src in ps:
   if src.parent!=trash_dir(): raise ValueError('Elemento non nel cestino')
   info=trash_dir().parent/'info'/(src.name+'.trashinfo')
   lines=info.read_text().splitlines(); original=next((urllib.parse.unquote(v[5:]) for v in lines if v.startswith('Path=')),None)
   if not original or not os.path.isabs(original): raise ValueError('Percorso originale non disponibile')
   dst=unique(path(original)); dst.parent.mkdir(parents=True,exist_ok=True); shutil.move(str(src),str(dst)); info.unlink()
 elif op=='zip':
  dest=unique(p/name(a['name'])); sources=ps
  try:
   with zipfile.ZipFile(dest,'x',zipfile.ZIP_DEFLATED) as z:
    for src in sources:
     if src.is_symlink(): continue
     if src.is_dir():
      for r,ds,fs in os.walk(src,followlinks=False):
       ds[:]=[d for d in ds if not (P(r)/d).is_symlink()]; z.write(r,str(P(r).relative_to(src.parent)))
       for f in fs:
        v=P(r)/f
        if v!=dest and not v.is_symlink(): z.write(v,str(v.relative_to(src.parent)))
     else: z.write(src,src.name)
  except Exception:
   if dest.exists(): dest.unlink()
   raise
 elif op=='extract':
  dest=unique(p.with_name(p.stem)); dest.mkdir()
  try:
   with zipfile.ZipFile(p) as z:
    for i in z.infolist():
     target=(dest/i.filename).resolve()
     if dest.resolve()!=target and dest.resolve() not in target.parents: raise ValueError('Archivio non sicuro')
     if stat.S_ISLNK(i.external_attr>>16): raise ValueError('Link simbolico non supportato')
    z.extractall(dest)
  except Exception: shutil.rmtree(dest); raise
 elif op=='favorite' or op=='workspace':
  k='favorites' if op=='favorite' else 'workspaces'
  with LOCK:
   if str(p) in state[k]: state[k].remove(str(p))
   else: state[k].append(str(p))
   save()
 elif op=='meta':
  with LOCK: state['meta'][str(p)]={'tags':str(a.get('tags',''))[:300],'notes':str(a.get('notes',''))[:4000]}; save()
 elif op=='terminal':
  terminal=next((shutil.which(x) for x in ('x-terminal-emulator','xfce4-terminal','xterm','lxterminal','konsole') if shutil.which(x)),None)
  if not terminal: raise ValueError('Nessun terminale installato')
  subprocess.Popen([terminal],cwd=p,start_new_session=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 elif op=='text':
  with p.open('rb') as f: content=f.read(131072)
  return {'text':content.decode('utf-8',errors='replace')}
 elif op=='drives': return {'drives':mounts()}
 elif op in ('device-open','device-unmount'):
  if op=='device-unmount' and transfers.STATUS['active']: raise ValueError('Attendi la fine del trasferimento prima di smontare')
  if not DEVICES: raise ValueError('Servizio dispositivi non inizializzato')
  ident=str(a.get('id',''))
  LOG.info('%s: %s',op,ident)
  target=DEVICES.action(ident,op=='device-unmount')
  if op=='device-unmount': return {'path':''}
  # Return the first directory listing in the same response, without another
  # volume-monitor scan or a second FUSE probe.
  rows=listing(P(target),hidden)
  LOG.info('device-open: OK (%d elementi)',len(rows))
  return {'path':target,'items':rows,'storage':storage(P(target))}
 else: raise ValueError('Operazione sconosciuta')
 return {'ok':True,'state':state}
class Handler(BaseHTTPRequestHandler):
 def log_message(self,*a): pass
 def valid(self): return self.headers.get('Host')==f'127.0.0.1:{self.server.server_port}'
 def send(self,data,typ='application/json',code=200):
  if isinstance(data,str): data=data.encode()
  self.send_response(code); self.send_header('Content-Type',typ); self.send_header('Content-Length',str(len(data))); self.send_header('Cache-Control','no-store'); self.send_header('X-Content-Type-Options','nosniff'); self.send_header('Referrer-Policy','no-referrer'); self.send_header('Cross-Origin-Resource-Policy','same-origin'); self.send_header('Content-Security-Policy',"default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self'; img-src 'self' data:; media-src 'self'; frame-src 'self'; object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"); self.end_headers(); self.wfile.write(data)
 def do_POST(self):
  if not self.valid() or self.path!='/'+TOKEN+'/api' or self.headers.get('X-FileHub')!=TOKEN or self.headers.get('Origin') not in (None,f'http://127.0.0.1:{self.server.server_port}'): return self.send('{}',code=403)
  try:
   n=int(self.headers.get('Content-Length','0'))
   if n>1048576: raise ValueError('Richiesta troppo grande')
   a=json.loads(self.rfile.read(n)); self.send(json.dumps(api(a),ensure_ascii=False))
  except Exception as e:
   if 'a' in locals() and a.get('op') in ('device-open','device-unmount','list','copy','move','duplicate','drives'): LOG.exception('API %s: %s',a.get('op'),e)
   self.send(json.dumps({'error':str(e)},ensure_ascii=False),code=400)
 def do_GET(self):
  if not self.valid() or not self.path.startswith('/'+TOKEN+'/'): return self.send('Accesso negato','text/plain',403)
  u=urllib.parse.urlsplit(self.path); key=u.path.split('/')[-1]
  if key in ('','index.html','app.js','style.css','mountains.jpg','icon.png','orion-ai.png'):
   key=key or 'index.html'; return self.send((BASE/key).read_bytes(),{'index.html':'text/html; charset=utf-8','app.js':'text/javascript; charset=utf-8','style.css':'text/css; charset=utf-8','mountains.jpg':'image/jpeg','icon.png':'image/png','orion-ai.png':'image/png'}[key])
  if key=='preview':
   try:
    p=path(urllib.parse.parse_qs(u.query)['p'][0]); m=mimetypes.guess_type(p.name)[0] or ''
    if m not in ('image/png','image/jpeg','image/gif','image/webp','image/bmp','image/avif','audio/mpeg','audio/wav','audio/ogg','audio/flac','video/mp4','video/webm','video/ogg','application/pdf'): raise ValueError('Tipo non supportato')
    if not p.is_file(): raise ValueError('File non disponibile')
    with p.open('rb') as f:
     size=os.fstat(f.fileno()).st_size; start=0; end=size-1; code=200; r=self.headers.get('Range',''); match=re.fullmatch(r'bytes=(\d*)-(\d*)',r)
     if match and size:
      a,b=match.groups(); start=int(a) if a else max(0,size-int(b or size)); end=min(size-1,int(b)) if a and b else size-1; code=206
      if start>end: return self.send('',code=416)
     self.send_response(code); self.send_header('Content-Type',m); self.send_header('X-Content-Type-Options','nosniff'); self.send_header('Cache-Control','no-store'); self.send_header('Accept-Ranges','bytes'); self.send_header('Content-Length',str(end-start+1)); self.send_header('Content-Security-Policy',"default-src 'none'; sandbox"); self.send_header('Cross-Origin-Resource-Policy','same-origin')
     if code==206: self.send_header('Content-Range',f'bytes {start}-{end}/{size}')
     self.end_headers(); f.seek(start); left=end-start+1
     while left:
      b=f.read(min(65536,left));
      if not b: break
      self.wfile.write(b); left-=len(b)
   except (BrokenPipeError,ConnectionResetError): pass
   except Exception as e:
    try: self.send(str(e),'text/plain',404)
    except OSError: pass
  else: self.send('Not found','text/plain',404)
from reveal import startup_targets
INITIAL, INITIAL_SELECTION = startup_targets(sys.argv[1:], HOME)
if INITIAL_SELECTION: LOG.info("REVEAL startup path=%r targets=%r",INITIAL,INITIAL_SELECTION)
if __name__=='__main__':
 server=ThreadingHTTPServer(('127.0.0.1',0),Handler); server.daemon_threads=True
 url=f'http://127.0.0.1:{server.server_port}/{TOKEN}/'; threading.Thread(target=server.serve_forever,daemon=True).start()
 import gi
 gi.require_version('Gtk','3.0');gi.require_version('WebKit2','4.1')
 from gi.repository import Gtk,WebKit2,Gio,GLib
 win=Gtk.Window(title='FileHub Pro');win.set_default_size(1510,900);win.set_wmclass('filehub-pro','filehub-pro');win.set_icon_from_file(str(BASE/'icon.png'))
 DEVICES=Devices(Gio,GLib,Gtk,win)
 ctx=WebKit2.WebContext.new_ephemeral();view=WebKit2.WebView.new_with_context(ctx)
 def policy(_,decision,typ):
  if typ==WebKit2.PolicyDecisionType.RESPONSE:return False
  uri=decision.get_navigation_action().get_request().get_uri()
  if uri.startswith(url) or uri=='about:blank':return False
  decision.ignore();return True
 view.connect('decide-policy',policy);view.connect('create',lambda *_:None);view.connect('permission-request',lambda _,req:(req.deny(),True)[1]);ctx.connect('download-started',lambda _,d:d.cancel())
 win.add(view);win.connect('delete-event',lambda *_:bool(transfers.STATUS['active']));win.connect('destroy',Gtk.main_quit);view.load_uri(url);win.show_all()
 try:Gtk.main()
 finally:server.shutdown();server.server_close()
