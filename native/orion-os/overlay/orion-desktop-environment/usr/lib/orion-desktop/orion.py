#!/usr/bin/env python3
from i18n import tr,language
import activation
import app_folders
import windows_menu
import bloom_visibility
import native_icons
import os,sys,subprocess,shutil,threading,queue,json,time,math,configparser,re,glob,concurrent.futures,signal,fcntl,copy
from pathlib import Path
from functools import lru_cache
# Direct execution must not bypass the non-root launcher.
if __name__ == "__main__" and os.geteuid() == 0:
 sys.exit("Orion Desktop: usa /usr/bin/orion-session o /usr/bin/orion-desktop per avviare la sessione non privilegiata.")
import tkinter as tk
from tkinter import ttk,filedialog,font as tkfont
import orion_dialogs as messagebox
import orion_dialogs as simpledialog
from PIL import Image,ImageTk,ImageDraw,ImageFilter,ImageOps,ImageFont,ImageChops,ImageGrab
from window_capture import capture_many
from neon_flyouts import surface as neon_surface
from organizer_panel import init_organizer,organizer_tick,organizer_refresh,add_desktop_app,open_organizer,clock_popup,weather_popup,weather_image
import datetime as dt
from android_core import desktop_package, RUNTIME as ANDROID_RUNTIME
from desktop_surface import desktop_directory,scan_directory,grid_slots,arrange,move_slot,ClickMonitor
from media_link import players as local_players, request as media_request
from system_controls import audio_state, audio_command, wifi_connect
from icon_theme import icon_roots, selected_theme, icon_names
BASE=Path(__file__).resolve().parent; A=BASE/'assets'; CONF=Path(os.environ.get('XDG_CONFIG_HOME',Path.home()/'.config'))/'orion-desktop'; CONF.mkdir(parents=True,exist_ok=True)
# Verified against the three supplied Debian packages; no fuzzy name matching.
HORIZON_APPS={
 'browser':{'id':'orionweb.desktop','name':'OrionWeb','exe':'/usr/bin/orionweb','icon':'orionweb','class':'OrionWeb','asset':'browser','size':512},
 'store':{'id':'horizon-store.desktop','name':'Horizon Store','exe':'/usr/bin/horizon-store','icon':'horizon-store','class':'HorizonStore','asset':'store','size':512},
 'music':{'id':'aura-music.desktop','name':'Aura Music','exe':'/usr/bin/aura-music','icon':'aura-music','class':'aura-music','asset':'music','size':512},
}
HORIZON_BY_ID={v['id']:v for v in HORIZON_APPS.values()}
SHELL_APP={'id':'orion-shell.desktop','name':'Shell','icon':'orion-shell','class':'OrionShell','exe':'/usr/bin/orion-shell','file':'/usr/share/applications/orion-shell.desktop'}
TERMINAL_IDS={'xfce4-terminal.desktop','org.xfce.terminal.desktop','xterm.desktop','debian-xterm.desktop','lxterminal.desktop','org.gnome.Terminal.desktop','org.kde.konsole.desktop'}
def executable(path):return os.path.isfile(path) and os.access(path,os.X_OK)
def branded_icon(app):
 if app.get('id') in ('orion-play.desktop','orionplay.desktop') and Path('/usr/share/icons/hicolor/256x256/apps/orion-play.png').is_file():return Path('/usr/share/icons/hicolor/256x256/apps/orion-play.png')
 if app.get('id') in ('orionplay-ps.desktop','orion-play-ps.desktop','orionplayps.desktop'):return A/'orion-play-ps.png'
 if app.get('id') in ('orion-play.desktop','orionplay.desktop'):return A/'orion-play.png'
 if app.get('id')==app_folders.ADOBE:
  for member in app.get('folder',[]):
   icon=Path(member.get('icon',''))
   if 'photoshop' in member['name'].casefold() and icon.is_absolute() and icon.suffix.lower() in ('.png','.svg') and icon.is_file():return icon
  return A/'photoshop-folder.png'
 if app.get('id')=='orion-shell.desktop' or app.get('name','').casefold() in ('shell','orion shell'):return A/'shell.png'
 if app.get('id')=='orion-ai.desktop':return A/'orion-ai.png'
 if app.get('id')=='orion-files.desktop':return Path('/usr/share/icons/hicolor/scalable/apps/orion-files.svg')
 if app.get('id')=='orion-settings.desktop':return A/'settings.svg'
 if app.get('id')=='orion-control-center.desktop':return A/'control-center.svg'
 if app.get('id')=='orion-installer.desktop':return A/'installer.png'
 if app.get('id')=='orion-os-installer.desktop':return A/'installer.png'
 v=HORIZON_BY_ID.get(app.get('id')) or next((a for a in HORIZON_APPS.values() if a['icon']==app.get('icon')),None)
 if v:
  # Orion's visual identity is independent of the installed application theme.
  return A/(v['asset']+'.png')
 if app.get('id') in TERMINAL_IDS or app.get('icon') in ('utilities-terminal','xfce4-terminal','org.xfce.terminal','xterm','lxterminal'):return A/'terminal.png'
 return None
@lru_cache(maxsize=24)
def theme_index(directory):
 out={}
 for base,_,files in os.walk(directory):
  for filename in files:
   path=Path(base)/filename
   if path.suffix in ('.svg','.png','.xpm') and path.is_file():out.setdefault(path.stem,[]).append(str(path))
 return out
def theme_icon_paths(name,theme,roots):
 # The selected theme wins over PNGs from unrelated icon themes.
 if not name or Path(name).name!=name:return []
 pending=[theme];seen=set();out=[]
 while pending:
  current=pending.pop(0)
  if not current or current in seen or Path(current).name!=current:continue
  seen.add(current)
  for root in roots:
   directory=root/current
   if not directory.is_dir():continue
   paths=theme_index(str(directory)).get(name,[])
   out.extend(sorted(paths,key=lambda p:(not ('scalable' in p or '48x48' in p or '64x64' in p),not p.endswith('.svg'),p)))
   try:
    conf=configparser.ConfigParser(interpolation=None,strict=False);conf.read(directory/'index.theme',encoding='utf-8')
    pending.extend(x.strip() for x in conf.get('Icon Theme','Inherits',fallback='').split(',') if x.strip())
   except (OSError,ValueError,configparser.Error):pass
 return list(dict.fromkeys(out))
def match_window(window,apps):
 apps=app_folders.flatten(apps)
 raw=window.get('class','').casefold();
 special=native_icons.match_external(window,apps)
 if special:
  result=dict(special)
  if window.get("native_icon"):result["icon"]=window["native_icon"]
  return result
 if 'orion-android.' in raw:
  match=next((a for a in apps if desktop_package(a.get('id','')) and raw.endswith('orion-android.'+desktop_package(a['id']).casefold())),None)
  if match:return dict(match)
 tokens=set(raw.split('.'))|{raw,raw.split('.',1)[-1]};name=window.get('name','').casefold()
 for a in apps:
  aid=a.get('id','').removesuffix('.desktop')
  if aid.startswith('orion-webapp-') and (aid.casefold() in tokens or ('--webapp\x00'+aid.removeprefix('orion-webapp-')+'\x00') in window.get('app_hint','')):return dict(a)
 if tokens & {'orionshell','orion-shell'} or 'orion-shell' in window.get('app_hint','') or name in ('shell','orion shell'):return dict(SHELL_APP)
 for v in HORIZON_APPS.values():
  aliases={v['class'].casefold(),v['icon'].casefold(),v['name'].casefold()}
  if tokens & aliases or any(x in window.get('app_hint','') for x in ('/usr/lib/'+v['icon']+'/',v['exe'])):return dict(v)
  # Qt may use a generic WM_CLASS; fall back only to the exact application title prefix/suffix.
  n=v['name'].casefold()
  if not window.get('app_hint') and (name==n or name.startswith(n+' — ') or name.startswith(n+' · ') or name.endswith(' — '+n)):return dict(v)
 for ident,aliases,path,title in [('orion-control-center.desktop',{'orion-control-center','orioncontrolcenter'},'/usr/lib/orion-control-center/','orion control center'),('orion-settings.desktop',{'orion-settings','orion_settings.py','orion_settings'},'orion_settings.py','impostazioni · orion'),('orion-files.desktop',{'orion-files','orion_files.py','orion_files'},'orion_files.py','orion files'),('orion-installer.desktop',{'orion-installer','orion_installer.py','orion_installer'},'orion_installer.py','orion installer'),('orion-os-installer.desktop',{'orion-os-installer','os_installer.py'},'os_installer.py','installazione di orion os')]:
  if tokens & aliases or path in window.get('app_hint','') or name==title:
   return next((a for a in apps if a['id']==ident),{'id':ident,'icon':ident.removesuffix('.desktop'),'name':window.get('name','')})
 if tokens & {'xfce4-terminal','x-terminal-emulator','xterm','lxterminal','terminal','org.xfce.terminal','konsole'}:
  return next((a for a in apps if a['id'] in TERMINAL_IDS),{'id':'xfce4-terminal.desktop','icon':'utilities-terminal','name':'Terminale'})
 matched=next((a for a in apps if (a.get('class','').casefold() in tokens and a.get('class')) or a['id'].removesuffix('.desktop').casefold() in tokens),None)
 if matched:
  result=dict(matched)
  if window.get('native_icon') and result.get('icon','') in native_icons.GENERIC:result['icon']=window['native_icon']
  return result
 return {'icon':window.get('native_icon') or window.get('class','').split('.')[-1].lower(),'name':window.get('name','')}
from prefstore import DEFAULT,load as load_prefs,update as update_prefs
prefs=load_prefs();_saved_prefs=copy.deepcopy(prefs)
def save():
 global _saved_prefs
 changes={k:v for k,v in prefs.items() if v!=_saved_prefs.get(k)}
 data=update_prefs(changes);prefs.clear();prefs.update(data);_saved_prefs=copy.deepcopy(prefs)
def run(args,timeout=5):
 try:
  r=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,timeout=timeout);return r.returncode,r.stdout.strip(),r.stderr.strip()
 except Exception as e:return 127,'',str(e)
def seasonal_tracker(day=None):
 day=day or dt.date.today();return day.month==12 or day.month==1 and day.day<=15
def launch(args):
 try: subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True);return True
 except OSError:return False
def first(*args):
 for x in args:
  if shutil.which(x[0]) and launch(x):return True
 return False
def apps_scan():
 cfg=app_folders.load();menu_state=windows_menu.read_state();out={}; dirs=[Path(os.environ.get('XDG_DATA_HOME',Path.home()/'.local/share'))/'applications',*[Path(p)/'applications' for p in os.environ.get('XDG_DATA_DIRS','/usr/local/share:/usr/share').split(':')]]; seen=set()
 for d in dirs:
  for p in sorted(d.rglob('*.desktop')) if d.exists() else []:
   ident=str(p.relative_to(d)).replace('/','-')
   if ident in ('orion-os-installer.desktop','minios-installer.desktop','minios-image-builder.desktop','minios-configurator.desktop') and not executable('/usr/bin/orion-build-release'):continue
   if ident in seen or ident in ('orion-preview.desktop','waydroid.desktop','Waydroid.desktop','waydroid.app.install.desktop','orion-apk-installer.desktop','orion-android.desktop','orion-android-watch.desktop') or (ident=='minios-installer.desktop' and executable('/usr/bin/orion-os-installer')) or (ident=='xfce-settings-manager.desktop' and executable('/usr/bin/orion-settings')):continue
   seen.add(ident)
   try:
    c=configparser.ConfigParser(interpolation=None,strict=False);c.optionxform=str;c.read(p,encoding='utf-8');s=c['Desktop Entry'];
    raw_name=s.get('Name',ident)
    if bloom_visibility.hidden(ident,s,menu_state):continue
    if windows_menu.windows_entry(ident,s):
     from neutron_remove import stale_entry
     if stale_entry(p):continue
    if app_folders.blocked(ident,raw_name):continue
    if s.get('Type')!='Application' or s.get('Hidden','').lower()=='true' or not s.get('Exec'):continue
    if (ident.lower() in ('collider.desktop','it.neutron.collider.desktop','com.neutron.collider.desktop') or s.get('Name','').casefold()=='collider') and (shutil.which('mudhut') or (Path.home()/'.local/bin/mudhut').is_file()):continue
    if s.get('X-Orion-Recovered')=='true' and re.fullmatch(r'orion-webapp-[a-z0-9][a-z0-9-]{0,62}\.desktop',ident):
     if not (Path('/usr/share/orion-webapps')/(ident.removeprefix('orion-webapp-').removesuffix('.desktop')+'.json')).is_file():
      if p.parent==dirs[0]:p.unlink(missing_ok=True)
      continue
    te=s.get('TryExec');
    if te and not shutil.which(te):continue
    name={'minios-installer.desktop':'Orion OS Installer','minios-image-builder.desktop':'Orion Image Builder','minios-configurator.desktop':'Configurazione sistema'}.get(ident,s.get('Name['+language()+']',s.get('Name',ident)));out[ident]={'id':ident,'name':name,'file':str(p),'icon':s.get('Icon','application-x-executable'),'class':s.get('StartupWMClass',''),'exec':s.get('Exec',''),'windows_primary':windows_menu.is_primary(ident,s,menu_state)}
   except Exception:continue
 # Recover packaged Orion WebApps from their manifests when a launcher is missing.
 if executable('/usr/bin/orionweb'):
  import json
  for manifest in Path('/usr/share/orion-webapps').glob('*.json'):
   aid=manifest.stem;pkg='orion-webapp-'+aid;ident=pkg+'.desktop'
   if ident in seen or not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,62}',aid):continue
   try:
    m=json.loads(manifest.read_text());r=subprocess.run(['/usr/bin/dpkg-query','-W','-f=${db:Status-Status}',pkg],capture_output=True,text=True,timeout=2)
    if r.returncode or r.stdout!='installed' or m.get('id')!=aid:continue
    name=str(m['name']).replace('\n',' ').replace('\r',' ').replace('\\','\\\\')[:100];local=dirs[0]/ident;local.parent.mkdir(parents=True,exist_ok=True)
    if not local.exists():local.write_text(f'[Desktop Entry]\nType=Application\nName={name}\nExec=/usr/bin/orionweb --webapp {aid}\nIcon={pkg}\nStartupWMClass={pkg}\nTerminal=false\nX-Orion-Recovered=true\n')
    out[ident]={'id':ident,'name':name,'file':str(local),'icon':pkg,'class':pkg}
   except (OSError,ValueError,KeyError,subprocess.SubprocessError):continue
 # Exact launcher paths also work if the desktop entry is missing or not yet indexed.
 for v in HORIZON_APPS.values():
  if executable(v['exe']) and (v['id'] not in seen or v['id'] in out):out[v['id']]={**v,'file':'/usr/share/applications/'+v['id']}
  else:out.pop(v['id'],None)
 # ORION_SNAPSHOT_SCAN_V1
 import release_access
 out=release_access.filter_rows(out)
 priority=['orion-files.desktop','thunar.desktop','orion-settings.desktop','xfce-settings-manager.desktop','orion-shell.desktop','orionweb.desktop','horizon-store.desktop','aura-music.desktop','ristretto.desktop','xfce4-taskmanager.desktop']; return sorted(app_folders.group(windows_menu.filter_apps(out.values(),menu_state),cfg),key=lambda x:(priority.index(x['id']) if x['id'] in priority else len(priority),x['name'].casefold()))
def app_launch(a):
 v=HORIZON_BY_ID.get(a.get('id'))
 return executable(v['exe']) and launch([v['exe']]) if v else launch(['gio','launch',a['file']])
def split_nm(s):return [v.replace('\\:',':').replace('\\\\','\\') for v in re.split(r'(?<!\\):',s)]
def parse_windows(s,with_pid=False):
 out=[]
 for line in s.splitlines():
  x=line.split(None,5 if with_pid else 4)
  if len(x)!=(6 if with_pid else 5) or not x[0].startswith('0x'):continue
  if with_pid:
   ident,desk,pid,cls,host,name=x;hint=''
   try:
    if int(pid)>0:
     cmd=Path('/proc')/pid/'cmdline'
     if cmd.stat().st_uid==os.getuid():hint=cmd.read_bytes()[:8192].decode(errors='replace')
   except (OSError,ValueError):pass
   out.append({'id':ident,'desk':desk,'class':cls,'host':host,'name':name,'pid':pid,'app_hint':hint})
  else:out.append({'id':x[0],'desk':x[1],'class':x[2],'host':x[3],'name':x[4]})
 return out
def scan_ewmh_windows():
 # wmctrl -l/-lx can crash when a window vanishes mid-query. Read EWMH
 # client IDs independently, then query each live client. A failed client
 # does not invalidate the entire list or prevent the next scan.
 rc,raw,_=run(['xprop','-root','_NET_CLIENT_LIST'],2)
 if rc:return None
 ids=re.findall(r'0x[0-9a-fA-F]+',raw);out=[]
 for wid in ids:
  if int(wid,16)==0:continue
  rc,raw,_=run(['xprop','-id',wid,'-notype','_NET_WM_WINDOW_TYPE','_NET_WM_NAME','WM_NAME','WM_CLASS','_NET_WM_PID','_NET_WM_DESKTOP','_NET_WM_STATE'],1)
  if rc:continue
  props={line.split(' = ',1)[0]:line.split(' = ',1)[1] for line in raw.splitlines() if ' = ' in line}
  typ=props.get('_NET_WM_WINDOW_TYPE','');states=props.get('_NET_WM_STATE','')
  if any(k in typ for k in ('_NET_WM_WINDOW_TYPE_DESKTOP','_NET_WM_WINDOW_TYPE_DOCK','_NET_WM_WINDOW_TYPE_NOTIFICATION','_NET_WM_WINDOW_TYPE_TOOLTIP','_NET_WM_WINDOW_TYPE_MENU','_NET_WM_WINDOW_TYPE_SPLASH')) or '_NET_WM_STATE_SKIP_TASKBAR' in states:continue
  name=props.get('_NET_WM_NAME',props.get('WM_NAME','')).strip('"')
  if name=='Orion Desktop · S.B Horizon' or name=='Orion Dynamic Panel':continue
  cls='.'.join(re.findall(r'"([^"\n]*)"',props.get('WM_CLASS','')));pid=props.get('_NET_WM_PID','0');desk=props.get('_NET_WM_DESKTOP','0');hint=''
  if pid==str(os.getpid()) and name.endswith(' · Orion'):continue
  try:
   if int(pid)>0:
    cmd=Path('/proc')/pid/'cmdline'
    if cmd.stat().st_uid==os.getuid():hint=cmd.read_bytes()[:8192].decode(errors='replace')
  except (OSError,ValueError):pass
  out.append({'id':wid,'desk':desk if desk!='4294967295' else '-1','class':cls,'host':'','name':name or cls or 'Finestra','pid':pid,'app_hint':hint})
 return out
BG='#101128';FG='#f5f2ff'; MUT='#c4b8ec';BLUE='#9e57f5'; CYAN='#73e9ff'; PURPLE='#ce89ff'
def glass_surface(w,h,selected=False,radius=13):
 return ImageTk.PhotoImage(neon_surface(w,h,selected,radius))
class GlassText(tk.Canvas):
 def __init__(self,parent,text=''):
  super().__init__(parent,bg=BG,highlightthickness=0,bd=0,height=48,width=100);self.value=tr(str(text));self.bind('<Configure>',self.paint)
 def configure(self,cnf=None,**kw):
  if cnf:kw.update(cnf)
  if 'text' in kw:self.value=tr(str(kw.pop('text')));self.after_idle(self.paint)
  if kw:super().configure(**kw)
 config=configure
 def cget(self,key):return self.value if key=='text' else super().cget(key)
 def paint(self,e=None):
  w=self.winfo_width()
  if w<30:return
  self.delete('all');t=self.create_text(14,12,text=self.value,fill=FG,anchor='nw',width=max(10,w-28),font=('Sans',10),justify='left');box=self.bbox(t);h=max(42,(box[3] if box else 24)+12)
  if int(super().cget('height'))!=h:super().configure(height=h)
  # Status text belongs to the outer glass, not a second panel.
  if getattr(self,'card',False):
   self.photo=glass_surface(w,h,True);back=self.create_image(0,0,image=self.photo,anchor='nw');self.tag_lower(back)
class GlassList(tk.Canvas):
 # Canvas-based selectable rows with real wrapping; Listbox itself cannot wrap.
 def __init__(self,parent,height=6):
  super().__init__(parent,bg=BG,highlightthickness=0,bd=0,height=max(100,min(235,height*31)),width=120,takefocus=1,cursor='hand2');self.items=[];self.selected=None;self.refs=[];self.rows=[];self.row_indices=[];self.scheduled=False;self.page=0;self.pages=1;self.budget=1000;self.page_size=1;self._page_bar=None
  self.bind('<Configure>',lambda e:self.schedule());self.bind('<Button-1>',self.pick);self.bind('<Button-4>',lambda e:self.wheel(-1));self.bind('<Button-5>',lambda e:self.wheel(1));self.bind('<MouseWheel>',lambda e:self.wheel(-1 if e.delta>0 else 1));self.bind('<Up>',lambda e:self.move(-1));self.bind('<Down>',lambda e:self.move(1))
 def schedule(self):
  if not self.scheduled:self.scheduled=True;self.after_idle(self.paint)
 def insert(self,index,value):
  if index=='end':self.items.append(str(value))
  else:self.items.insert(int(index),str(value))
  self.schedule()
 def delete(self,first,last=None):
  # Public compatibility with the original listbox API; canvas items use the base method.
  if first=='all' and last is None:return super().delete(first)
  first=int(first);end=len(self.items)-1 if last=='end' else first if last is None else int(last);del self.items[first:end+1];self.selected=None;self.page=0;self.schedule()
 def curselection(self):return () if self.selected is None or self.selected>=len(self.items) else (self.selected,)
 def selection_set(self,index):
  if self.items:
   self.selected=max(0,min(len(self.items)-1,int(index)))
   if self.selected not in self.row_indices:self.page=self.selected//max(1,self.page_size)
   self.schedule()
 def pick(self,e):
  self.focus_set();y=e.y
  if self._page_bar is not None and y>=self._page_bar:
   self.page=max(0,min(self.pages-1,self.page+(-1 if e.x<self.winfo_width()/2 else 1)));self.paint();return 'break'
  for i,(a,b) in enumerate(self.rows):
   if a<=y<=b:self.selection_set(self.row_indices[i]);break
 def move(self,delta):
  self.selection_set((self.selected if self.selected is not None else -1)+delta);return 'break'
 def wheel(self,delta):return 'break'
 def set_budget(self,budget):
  if self.budget!=budget:self.budget=budget;self.schedule()
 def page_rows(self,rowheight):
  n=len(self.items);full=n*rowheight+6;bar=28 if full>self.budget else 0
  self.page_size=max(1,(self.budget-6-bar)//rowheight) if bar else max(1,n)
  self.pages=max(1,math.ceil(n/self.page_size));self.page=max(0,min(self.page,self.pages-1));self._page_bar=None
  return range(self.page*self.page_size,min(n,(self.page+1)*self.page_size))
 def finish_rows(self,w,y):
  if self.pages>1:
   self._page_bar=y;self.create_text(16,y+13,text='‹',fill=FG,anchor='w',font=('Sans',13,'bold'));self.create_text(w-16,y+13,text='›',fill=FG,anchor='e',font=('Sans',13,'bold'));self.create_text(w/2,y+13,text=f'Pagina {self.page+1} / {self.pages}',fill=MUT,font=('Sans',9));y+=28
  h=max(35,y+2)
  if int(self.cget('height'))!=h:self.configure(height=h)
  self.configure(scrollregion=(0,0,w,h));self.yview_moveto(0)
 def paint(self):
  self.scheduled=False;w=self.winfo_width()
  if w<40:return
  super().delete('all');self.refs=[];self.rows=[];self.row_indices=[];y=3
  compact=self.winfo_screenheight()<650;rh=37 if compact else 47
  for i in self.page_rows(rh+5):
   value=self.items[i];photo=glass_surface(w-6,rh,i==self.selected);self.refs.append(photo);self.create_image(3,y,image=photo,anchor='nw');font=tkfont.Font(family='Sans',size=9 if compact else 10);limit=max(10,w-34);short=value.replace('\n',' ')
   if font.measure(short)>limit:
    while short and font.measure(short+'…')>limit:short=short[:-1]
    short+='…'
   self.create_text(15,y+rh/2,text=short,fill=FG,anchor='w',font=('Sans',9 if compact else 10));self.rows.append((y,y+rh));self.row_indices.append(i);y+=rh+5
  self.finish_rows(w,y)
class WifiList(GlassList):
 def __init__(self,parent,height=5):
  super().__init__(parent,height);self.configure(height=height*56);self.network_meta=[]
 def paint(self):
  self.scheduled=False;w=self.winfo_width()
  if w<60:return
  tk.Canvas.delete(self,'all');self.refs=[];self.rows=[];self.row_indices=[];y=3
  rh=43 if self.winfo_screenheight()<650 else 54
  for i in self.page_rows(rh+5):
   value=self.items[i]
   ssid,security,active,signal=self.network_meta[i] if i<len(self.network_meta) else (value,'','',0)
   current=active=='*';selected=current or self.selected==i
   photo=glass_surface(w-6,rh,selected,12);self.refs.append(photo);self.create_image(3,y,image=photo,anchor='nw')
   cx,cy=27,y+rh/2+3
   for j,r in enumerate((16,11,6)):
    self.create_arc(cx-r,cy-r,cx+r,cy+r,start=45,extent=90,style='arc',width=3,outline='#dfb8ff' if signal>=((3-j)*23) else '#655a88')
   self.create_oval(cx-2,cy-2,cx+2,cy+2,fill='#dfb8ff',outline='')
   title=ssid if len(ssid)<=max(9,(w-90)//8) else ssid[:max(8,(w-90)//8-1)]+'…'
   self.create_text(54,y+5,text=title,anchor='nw',fill=FG,font=('Sans',11,'bold'))
   secure=security.strip() not in ('','--','NONE','OWE');sub=('Connesso · ' if current else '')+('Sicuro ('+security+')' if secure else 'Aperta' if security!='OWE' else 'Crittografia OWE')
   self.create_text(54,y+23,text=sub[:max(14,(w-85)//6)],anchor='nw',fill='#db92ff' if current else MUT,font=('Sans',9))
   if current:
    self.create_oval(w-35,y+15,w-13,y+37,fill='#9344ee',outline='#c986ff');self.create_line(w-30,y+26,w-26,y+30,w-18,y+21,fill='white',width=2,capstyle='round',joinstyle='round')
   elif secure:
    self.create_arc(w-31,y+16,w-17,y+32,start=0,extent=180,style='arc',outline=MUT,width=2);self.create_rectangle(w-32,y+24,w-16,y+38,outline=MUT,width=2)
   self.rows.append((y,y+rh));self.row_indices.append(i);y+=rh+5
  self.finish_rows(w,y)
class GlassCheck(tk.Canvas):
 def __init__(self,parent,text,variable,command=None,eye=False):
  super().__init__(parent,bg=parent.cget('bg'),height=(27 if parent.winfo_screenheight()<650 else 34) if not eye else 35,width=110 if eye else 150,highlightthickness=0,bd=0,takefocus=1,cursor='hand2');self.label=text;self.var=variable;self.command=command;self.eye=eye
  self.bind('<Configure>',self.paint);self.bind('<Button-1>',self.toggle);self.bind('<space>',self.toggle);self.bind('<Return>',self.toggle);self.bind('<FocusIn>',self.paint);self.bind('<FocusOut>',self.paint);self.var.trace_add('write',lambda *_:self.paint() if self.winfo_exists() else None)
 def toggle(self,e=None):
  self.focus_set();self.var.set(not self.var.get());self.command and self.command();return 'break'
 def paint(self,e=None):
  if not self.winfo_exists():return
  self.delete('all');w=self.winfo_width();h=self.winfo_height();on=self.var.get();c='#d8a2ff' if on else '#9183c0';cy=h/2
  if self.eye:
   x=19;self.create_line(x-13,cy,x-5,cy-7,x+5,cy-7,x+13,cy,x+5,cy+7,x-5,cy+7,x-13,cy,smooth=True,width=2,fill=c);self.create_oval(x-4,cy-4,x+4,cy+4,outline=c,width=2)
   if on:self.create_line(x-13,cy+9,x+13,cy-9,fill=c,width=2)
   self.create_text(39,cy,text='Nascondi' if on else 'Mostra',fill=FG,anchor='w',font=('Sans',9))
  else:
   self._tile=glass_surface(24,24,on,6);self.create_image(3,cy-12,image=self._tile,anchor='nw')
   if on:self.create_line(8,cy,13,cy+5,22,cy-5,fill='white',width=2,capstyle='round',joinstyle='round')
   self.create_text(37,cy,text=tr(self.label),fill=FG,anchor='w',font=('Sans',10),width=max(10,w-40))
  if self.focus_get()==self:self.create_rectangle(1,1,w-2,h-2,outline='#b67af3',dash=(2,2))
class GlassButton(tk.Canvas):
 def __init__(self,parent,text,command,small=False):
  super().__init__(parent,bg=parent.cget('bg'),highlightthickness=0,bd=0,height=30 if small else (36 if parent.winfo_screenheight()<650 else 42),width=34 if small else 88,takefocus=1,cursor='hand2');self.label=text;self.command=command;self.small=small;self.hovered=False
  self.bind('<Configure>',self.paint);self.bind('<Enter>',lambda e:self.hover(True));self.bind('<Leave>',lambda e:self.hover(False));self.bind('<FocusIn>',self.paint);self.bind('<FocusOut>',self.paint);self.bind('<Button-1>',lambda e:self.focus_set());self.bind('<ButtonRelease-1>',self.invoke);self.bind('<Return>',self.invoke);self.bind('<space>',self.invoke)
 def hover(self,v):self.hovered=v;self.paint()
 def invoke(self,e=None):
  if e and getattr(e,'num',None)==1 and not (0<=e.x<=self.winfo_width() and 0<=e.y<=self.winfo_height()):return
  self.command()
 def paint(self,e=None):
  self.delete('all');w=self.winfo_width();h=self.winfo_height();r=11 if not self.small else 13
  if w<4 or h<4:return
  active=self.hovered or self.focus_get()==self
  compact=self.winfo_screenheight()<650;pad=7 if compact else 10;text=self.create_text(w/2 if self.small else 14,h/2 if self.small else pad,text=tr(self.label),anchor='center' if self.small else 'nw',fill=FG,font=('Sans',13 if self.small else 9 if compact else 10,'normal' if self.small else 'bold'),width=max(10,w-28) if not self.small else 0)
  if not self.small:
   bbox=self.bbox(text);wanted=max(29 if compact else 39,(bbox[3] if bbox else 20)+pad)
   if int(self.cget('height'))!=wanted:self.configure(height=wanted)
   h=wanted
  self._photo=glass_surface(w,h,active or self.label in ('Connetti','Spegni'),radius=r);back=self.create_image(0,0,image=self._photo,anchor='nw');self.tag_lower(back,text)

class GlassSlider(tk.Canvas):
 def __init__(self,parent,from_=0,to=100):
  super().__init__(parent,bg=parent.cget('bg'),highlightthickness=0,bd=0,height=36,takefocus=1,cursor='hand2');self.low=from_;self.high=to;self.value=from_;self.enabled=True;self.bind('<Configure>',self.paint);self.bind('<Button-1>',self.move);self.bind('<B1-Motion>',self.move);self.bind('<Left>',lambda e:self.set(self.value-1) if self.enabled else None);self.bind('<Right>',lambda e:self.set(self.value+1) if self.enabled else None)
 def get(self):return self.value
 def set(self,v):self.value=max(self.low,min(self.high,float(v)));self.paint()
 def move(self,e):
  if self.enabled:self.focus_set();self.set(self.low+(self.high-self.low)*(e.x-15)/max(1,self.winfo_width()-69))
 def enable(self,enabled):
  if self.enabled!=enabled:self.enabled=enabled;self.configure(cursor='hand2' if enabled else 'arrow');self.paint()
 def paint(self,e=None):
  self.delete('all');w=self.winfo_width();h=self.winfo_height();start=15;end=max(start+1,w-54);x=start+(end-start)*(self.value-self.low)/(self.high-self.low);self.create_line(start,h/2,end,h/2,fill='#443568',width=5,capstyle='round');
  if not self.enabled:self.create_text(w-5,h/2,text='—',anchor='e',fill=MUT,font=('Sans',10,'bold'));return
  self.create_line(start,h/2,x,h/2,fill='#ad5bff',width=5,capstyle='round');self.create_oval(x-7,h/2-7,x+7,h/2+7,fill='#f7edff',outline='#bf79ff',width=2);self.create_text(w-5,h/2,text=f'{self.value:.0f}%',anchor='e',fill=FG,font=('Sans',10,'bold'))
class Orion:
 init_organizer=init_organizer;organizer_tick=organizer_tick;organizer_refresh=organizer_refresh;add_desktop_app=add_desktop_app;open_organizer=open_organizer;clock_popup=clock_popup;weather_popup=weather_popup
 def __init__(self,root,preview=False):
  self.root=root;self.preview=preview;self.open=False;self.page=0;self.folder_id=None;self.folder_parent_page=0;self.apps=apps_scan();self.windows=[];self.notifications=[];self.notifq=queue.Queue();self.events=queue.Queue();self.pool=concurrent.futures.ThreadPoolExecutor(max_workers=5);self.ping='—';self.ping_history=[];self.pop=None;self.photos=[];self.iconcache={};self.system_icon_theme=selected_theme();self.panelrefs=[];self.panels=[];self.closed=False;self.w=0;self.h=0;self.after_id=None;self.last_refresh=0;self.player='';self.panelimages={};self.focus=bool(prefs['focus']);self.wallpaper=Image.open(A/'wallpaper-v104.jpg').convert('RGB');self.orb=Image.open(A/'center105.png').convert('RGBA');self.bloom=Image.open(A/'bloom105.png').convert('RGBA');self.popup_anchor=None;self.dynamic=None;self.dynamic_visible=False;self.last_edge=0;self.app_foreground=False;self.active_pending=False;self.next_active=0;self.refresh_pending=False;self.custom=None;self.pending={};self.spinner_spots=[];self.spinner_angle=0;self.dynamic_signature=None;self.dynamic_refs=[];self.dynamic_canvas=None;self.window_pending=False;self.media_pending=False;self.playing=False;self.media_state={};self.audio_cache=None;self.last_app_scan=0;self.wallcache=None;self.skin_cache={};self.load_wallpaper()
  self.overlay=None;self.overlay_canvas=None;self.overlay_refs=[];self.overlay_hits=[];self.overlay_targets=[];self.overlay_mask=None;self.overlay_opened=0;self.desktop_dir=desktop_directory();self.desktop_entries=scan_directory(self.desktop_dir);self.desktop_page=0;self.desktop_cells=[];self.desktop_icons=[];self.desktop_selected=None;self.desktop_drag=None;self.desktop_last_click=None;self.desktop_art={};self.panel_apps={};self.close_target=None;self.hover_since=None;self.thumbnail=None;self.thumbnail_token=None;self.thumbnail_cache={};self.thumbnail_busy=False;self.thumbnail_epoch=0;self.desktop_scan_pending=False;self.popup_trigger=None;self.bloom_targets=[];self.capture_pending=False;self.last_capture=0;self.last_shell_press=None
  try:self.click_monitor=ClickMonitor()
  except (OSError,AttributeError):self.click_monitor=None
  self.assistant_live=False
  if not preview:
   if executable('/usr/bin/orion-ai'):launch(['/usr/bin/orion-ai','--background'])
   root.after(1000,self.assistant_tick)
  root.bind('<Control-Alt-space>',lambda event:self.assistant(),add='+')
  root.title('Orion Desktop · S.B Horizon');root.configure(bg=BG);root.protocol('WM_DELETE_WINDOW',self.exit)
  root._orion_map_modal=self.map_shaped
  if preview:root.geometry('1280x720')
  else:
   root.geometry(f'{root.winfo_screenwidth()}x{root.winfo_screenheight()}+0+0');root.overrideredirect(False)
   try:root.attributes('-type','desktop')
   except tk.TclError:pass
  self.c=tk.Canvas(root,bg=BG,highlightthickness=0);self.c.pack(fill='both',expand=True)
  self.c.bind('<Configure>',self.resize);self.c.bind('<Button-1>',self.click);self.c.bind('<B1-Motion>',self.drag_desktop);self.c.bind('<ButtonRelease-1>',self.drop_desktop);self.c.bind('<Button-3>',self.context);self.c.bind('<MouseWheel>',lambda e:self.paginate(1 if e.delta<0 else -1));self.c.bind('<Button-4>',lambda e:self.paginate(-1));self.c.bind('<Button-5>',lambda e:self.paginate(1));root.bind('<Escape>',lambda e:self.set_open(False) if e.widget in (self.c,self.root) else None);root.bind('<Left>',lambda e:self.paginate(-1) if e.widget in (self.c,self.root) else None);root.bind('<Right>',lambda e:self.paginate(1) if e.widget in (self.c,self.root) else None);root.bind('<Control-space>',lambda e:self.search());root.bind('<Return>',lambda e:self.set_open(not self.open) if e.widget==self.c or e.widget==self.root else None);root.bind('<F5>',lambda e:self.refresh_apps());root.bind('<Destroy>',self.destroy)
  self.style=ttk.Style(root);self.style.theme_use('clam');self.style.configure('.',background=BG,foreground=FG,fieldbackground='#152540',bordercolor='#30466a',font=('Sans',10));self.style.configure('TButton',background='#18335a',foreground=FG,padding=7);self.style.map('TButton',background=[('active','#28558b')]);self.style.configure('TProgressbar',background=BLUE,troughcolor='#1c2a43');self.style.configure('TEntry',fieldbackground='#211a40',foreground=FG);self.style.configure('TCombobox',fieldbackground='#211a40',foreground=FG);self.style.configure('Orion.TButton',background='#16284a',foreground=FG,bordercolor='#8e50bd',lightcolor='#16284a',darkcolor='#16284a',padding=(13,9),font=('Sans',10,'bold'),anchor='w');self.style.map('Orion.TButton',background=[('pressed','#233e70'),('active','#244675')],bordercolor=[('active','#66bfff'),('focus','#9b86fa')]);self.style.configure('Vertical.TScrollbar',background='#22385e',troughcolor=BG,bordercolor=BG,arrowcolor='#83acd8',lightcolor='#22385e',darkcolor='#22385e',arrowsize=10);self.style.configure('Orion.Small.TButton',padding=(7,2),background='#23345b',foreground=FG,font=('Sans',14,'bold'));self.root.option_add('*Listbox.background','#101f3a');self.root.option_add('*Listbox.foreground',FG);self.root.option_add('*Listbox.highlightThickness',1);self.root.option_add('*Listbox.highlightBackground','#304c77');self.root.option_add('*Listbox.borderWidth',0);self.root.option_add('*Listbox.relief','flat')
  if not preview:
   try:
    from notify_service import start
    start(self.notifq)
   except Exception as e:self.notifications.append(('Sistema','Notifiche non disponibili: '+str(e),time.time()))
  self.activation_pending=activation.pending();self.activation_button_rect=None;self.activation_reserve=None
  self.init_organizer()
  self.root.after(1500,self.activation_tick)
  self.root.after(35,self.popup_click_tick);self.root.after(1200,self.desktop_tick);self.root.after(100,self.tick);self.root.after(750,self.reload_preferences);self.root.after(1200,self.refresh);self.root.after(350,self.window_tick);self.root.after(120,self.animate_pending);self.root.after(600,self.media_tick);self.root.after(180,self.audio_tick);self.root.after(100,self.init_wm);self.root.after(150,self.visibility_tick)
 def reload_preferences(self):
  global _saved_prefs
  if self.closed:return
  data=load_prefs()
  if data!=_saved_prefs:
   old=copy.deepcopy(prefs);prefs.clear();prefs.update(data);_saved_prefs=copy.deepcopy(data);self.focus=bool(prefs['focus'])
   if old.get('wallpaper')!=data.get('wallpaper') or old.get('wallpaper_revision')!=data.get('wallpaper_revision'):self.load_wallpaper()
   if any(old.get(k)!=data.get(k) for k in ('wallpaper','wallpaper_revision','wallpaper_fit','bubble_scale','pins','focus','desktop_positions')):self.dynamic_signature=None;self.draw_desktop()
  self.root.after(750,self.reload_preferences)
 def load_wallpaper(self):
  self.wallcache=None
  try:self.custom=Image.open(prefs['wallpaper']).convert('RGB') if prefs['wallpaper'] else None
  except Exception:self.custom=None
 def init_wm(self):
  if not self.preview:
   wid=self.root.wm_frame();
   for state in ('below,sticky','skip_taskbar,skip_pager'):run(['wmctrl','-ir',wid,'-b','add,'+state])
   self.root.lower()
 def destroy(self,e):
  if e.widget==self.root:
   self.closed=True
   if self.click_monitor:self.click_monitor.close()
 def resize(self,e):
  if e.width<100 or e.height<100:return
  if self.after_id:self.root.after_cancel(self.after_id)
  self.after_id=self.root.after(100,lambda:self.layout(e.width,e.height))
 def layout(self,w,h):
  self.after_id=None;self.w=w;self.h=h;self.sx=w/1672;self.sy=h/941;self.scale=min(self.sx,self.sy);self.draw_desktop();
 def pos(self,x,y):return x*self.sx,y*self.sy
 def pix(self,im,size):return ImageTk.PhotoImage(im.resize(tuple(max(1,int(v)) for v in size),Image.Resampling.LANCZOS))
 def put(self,c,im,x,y,w,h,refs):
  p=self.pix(im,(w,h));refs.append(p);c.create_image(x,y,image=p,anchor='nw');return p
 def text(self,c,x,y,t,size=13,color=FG,anchor='center',weight='normal'):return c.create_text(x,y,text=tr(t),fill=color,font=('Sans',max(8,int(size*self.scale)),weight),anchor=anchor)
 def icon(self,app,size):
  brand=branded_icon(app); key=(str(brand) if brand else app.get('icon',''),size)
  if key in self.iconcache:return self.iconcache[key]
  name=key[0]; candidates=[]; themed=[]
  if brand:candidates=[name]
  elif os.path.isabs(name) and Path(name).is_file():candidates=[name]
  else:
   roots=icon_roots();names=icon_names(app);theme=getattr(self,'system_icon_theme','')
   # Explicit valid application paths have priority; otherwise use the installed theme.
   for n in names:themed.extend(theme_icon_paths(n,theme,roots))
   if os.path.isabs(name):candidates.append(name)
   if not themed:
    for n in names:
     candidates.extend(theme_icon_paths(n,'hicolor',roots))
     for root in [Path('/usr/share/pixmaps'),*roots]:
      for ext in ('.png','.svg','.xpm'):
       candidate=root/(n+ext)
       if candidate.is_file():candidates.append(str(candidate))
  ordered=list(dict.fromkeys(themed+candidates))
  for f in ordered[:30]:
   try:
    if f.endswith('.svg'):
     import io
     r=subprocess.run(['rsvg-convert','-w',str(size),'-h',str(size),f],capture_output=True,timeout=2);im=Image.open(io.BytesIO(r.stdout)).convert('RGBA')
    else:im=Image.open(f).convert('RGBA')
    im.thumbnail((size,size),Image.Resampling.LANCZOS);self.iconcache[key]=im;return im
   except Exception:pass
  im=Image.new('RGBA',(size,size));d=ImageDraw.Draw(im);d.rounded_rectangle((2,2,size-3,size-3),radius=size//4,fill='#254c86',outline='#8bdaff',width=2);d.text((size//2,size//2),app.get('name','?')[:1].upper(),fill='white',anchor='mm');self.iconcache[key]=im;return im
 def bloom_apps(self):
  # The asynchronous catalogue is not a visibility authority. Recheck flags,
  # user overrides and Windows component policy before the very first frame.
  apps=bloom_visibility.visible_apps(self.apps,HORIZON_BY_ID)
  if self.folder_id:
   folder=next((a for a in apps if a['id']==self.folder_id and 'folder' in a),None)
   if folder:return folder['folder']
   self.folder_id=None;self.page=0
  return apps
 def bloom_center(self):
  if self.folder_id:
   self.folder_id=None;self.page=self.folder_parent_page
   if self.overlay and self.overlay.winfo_exists():self.draw_overlay()
   else:self.draw_desktop()
  else:self.set_open(False)
 def enter_folder(self,a):
  self.dismiss_popup();self.folder_parent_page=self.page;self.folder_id=a['id'];self.page=0
  if self.overlay and self.overlay.winfo_exists():self.draw_overlay()
  else:self.open=True;self.draw_desktop()
 def bloom_tile(self,art,a,x,y,s,c,kind):
  # Same icon/label layout for the desktop and shaped overlay.
  size=max(16,round(64*s));key=self.app_key(a);ic=self.loading_icon(self.fitted(self.icon(a,112),size),key)
  iy=y-17*s;art.alpha_composite(ic,(round(x-size/2),round(iy-size/2)))
  self.spinner_spots.append((c,x,iy,size,key,kind))
  label=a['name'].replace('Adobe Photoshop','Photoshop') if self.folder_id else a['name'];font=self.bloom_font(max(9,round(13*s)));dr=ImageDraw.Draw(art)
  limit=124*s;words=label.split();lines=[];line=''
  for word in words:
   test=(line+' '+word).strip()
   if line and dr.textlength(test,font=font)>limit:lines.append(line);line=word
   else:line=test
  if line:lines.append(line)
  if len(lines)>2:lines=lines[:2];lines[1]+='…'
  if self.folder_id and len(lines)==1 and ' · ' in a.get('folder_label',''):
   detail=a['folder_label'].rsplit(' · ',1)[1].replace('Orion Windows ','Windows ').replace('Orion Native','Native')
   lines.append(detail)
  for i,t in enumerate(lines):
   while len(t)>1 and dr.textlength(t,font=font)>limit:t=t[:-2]+'…'
   dr.text((x,y+22*s+i*14*s),t,font=font,fill='#f8f6ff',anchor='mm',stroke_width=max(1,round(s)),stroke_fill='#121630')
  if 'folder' in a:
   r=max(7,round(10*s));bx=x+size*.43;by=iy+size*.40;dr.ellipse((bx-r,by-r,bx+r,by+r),fill='#30234e',outline='#bca7ff',width=max(1,round(s)));dr.text((bx,by),str(len(a['folder'])),fill='white',font=self.bloom_font(max(8,round(10*s))),anchor='mm')
 def bloom_font(self,size):
  try:return ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',size)
  except OSError:return ImageFont.load_default()
 def bloom_middle(self,art,x,y,s):
  if not self.folder_id:return
  dr=ImageDraw.Draw(art);r=round(82*s);dr.ellipse((x-r,y-r,x+r,y+r),fill='#101b3c',outline='#8574dc',width=max(1,round(2*s)))
  dr.line((x+23*s,y-21*s,x-23*s,y-21*s),fill='#f5f2ff',width=max(2,round(3*s)))
  dr.line((x-8*s,y-36*s,x-23*s,y-21*s,x-8*s,y-6*s),fill='#f5f2ff',width=max(2,round(3*s)),joint='curve')
  folder=next((a for a in self.apps if a['id']==self.folder_id),{});title=folder.get('name','Cartella').replace('Adobe Photoshop','Photoshop');font=self.bloom_font(max(9,round(14*s)))
  while len(title)>1 and dr.textlength(title,font=font)>140*s:title=title[:-2]+'…'
  dr.text((x,y+10*s),title,font=font,fill='#f5f2ff',anchor='mm');dr.text((x,y+29*s),'Indietro',font=self.bloom_font(max(8,round(11*s))),fill='#c4b8ec',anchor='mm')
 def draw_desktop(self):
  if not self.w or not self.h:return
  self.c.delete('all');self.photos=[];self.hits=[];self.bloom_targets=[];self.panelhits=[];self.spinner_spots=[v for v in self.spinner_spots if v[0] is not self.c]
  # Draw all desktop elements onto the real desktop canvas. No screenshot patches.
  source=self.custom if self.custom else self.wallpaper
  mode=prefs.get('wallpaper_fit','cover')
  key=(self.w,self.h,mode,id(source))
  if not self.wallcache or self.wallcache[0]!=key:
   if mode=='contain':bg=ImageOps.pad(source,(self.w,self.h),color='#030717',method=Image.Resampling.LANCZOS)
   elif mode=='stretch':bg=source.resize((self.w,self.h),Image.Resampling.LANCZOS)
   else:bg=ImageOps.fit(source,(self.w,self.h),method=Image.Resampling.LANCZOS)
   self.wallcache=(key,bg.convert('RGBA'))
  bg=self.wallcache[1].copy();cx=self.w/2;cy=self.h*.47;scale=self.scale
  def composite(im,x,y,side):
   im=im.resize((max(1,int(side)),max(1,int(side))),Image.Resampling.LANCZOS);bg.alpha_composite(im,(round(x-im.width/2),round(y-im.height/2)))
  self.activation_reserve=activation.rect(self.w,self.h,self.scale) if self.activation_pending else None;self.activation_button_rect=None
  self.paint_desktop_files(bg)
  if self.activation_reserve and not self.open:self.activation_button_rect=activation.paint(bg,self.activation_reserve)
  # Preserve the original Bloom artwork at its native aspect ratio. Only the
  # traced flower silhouette is composited; the wallpaper remains untouched.
  fw,fh=round(1672*scale),round(941*scale);fx=round(cx-fw/2);fy=round(cy-447*scale)
  if self.open:
   bg.alpha_composite(self.bloom.resize((fw,fh),Image.Resampling.LANCZOS),(fx,fy))
   points=[(836,255),(972,311),(1028,447),(972,583),(836,639),(700,583),(644,447),(700,311)]
   apps=self.bloom_apps();self.page=min(self.page,max(0,math.ceil(len(apps)/8)-1))
   self.bloom_middle(bg,cx,cy,scale)
   for (px,py),a in zip(points,apps[self.page*8:self.page*8+8]):
    x=fx+px*scale;y=fy+py*scale;self.bloom_tile(bg,a,x,y,scale,self.c,'bloom');self.hits.append((x,y,69*scale,lambda a=a:self.open_app(a),a.get('folder_label',a['name'])));self.bloom_targets.append({'x':x,'y':y,'r':69*scale,'app':a,'window':None,'dynamic':False})
   total=max(1,math.ceil(len(apps)/8))
   if total>1:
    for px,delta in [(cx-350*scale,-1),(cx+350*scale,1)]:
     composite(self.rounded(60,60),px,cy,57*scale);self.hits.append((px,cy,30*scale,lambda d=delta:self.paginate(d),'Pagina precedente' if delta<0 else 'Pagina successiva'))
  else:composite(self.orb,cx,cy,190*scale)
  self.hits.append((cx,cy,95*scale,lambda:self.bloom_center() if self.open else self.set_open(True),''))
  self.backdrop=bg.convert('RGB');self.put(self.c,self.backdrop,0,0,self.w,self.h,self.photos)
  if self.open:
   if total>1:
    for px,delta in [(cx-350*scale,-1),(cx+350*scale,1)]:
     q=10*scale;self.c.create_line(px-delta*q/2,cy-q,px+delta*q/2,cy,px-delta*q/2,cy+q,fill=FG,width=max(2,int(3*scale)),joinstyle='round',capstyle='round')
   n=min(total,9);start=max(0,min(self.page-4,total-n));y=cy+324*scale
   if total>1:
    for j in range(n):
     px=cx+(j-(n-1)/2)*18*scale;r=4.5*scale;self.c.create_oval(px-r,y-r,px+r,y+r,fill=CYAN if start+j==self.page else '#4c649e',outline='');self.hits.append((px,y,10*scale,lambda pg=start+j:self.go_page(pg),f'Pagina {start+j+1}'))
  self.c.bind('<Motion>',self.hover);self.c.bind('<Leave>',lambda e:(self.c.delete('tooltip'),self.root.after(220,lambda:self.thumbnail_leave(self.c))))
  self.draw_panels()
 def hover(self,e):
  self.c.delete('tooltip');self.panel_hover(e,self.c); hit=self.hit(e.x,e.y)
  if self.activation_hit(e.x,e.y):self.c.configure(cursor='hand2');return
  if not hit and not self.open and self.desktop_at(e.x,e.y):self.c.configure(cursor='hand2');return
  if hit:
   self.c.configure(cursor='hand2')
   if not hit[4]:return
   x,y=hit[0],hit[1]+hit[2]+14*self.scale;name=hit[4];w=min(self.w-16,max(90,min(300,len(name)*7)*self.scale));x=max(w/2+8,min(self.w-w/2-8,x));y=min(self.h-28,max(30,y));t=self.c.create_text(x,y,text=name,fill=FG,font=('Sans',max(8,int(11*self.scale))),width=max(30,w-12),justify='center',tags='tooltip');box=self.c.bbox(t)
   if box:
    if box[3]>self.h-5:self.c.move(t,0,self.h-5-box[3]);box=self.c.bbox(t)
    if box[1]<5:self.c.move(t,0,5-box[1]);box=self.c.bbox(t)
    b=self.c.create_rectangle(box[0]-6,box[1]-4,box[2]+6,box[3]+4,fill='#10233e',outline='#42658f',tags='tooltip');self.c.tag_lower(b,t)
  else:self.c.configure(cursor='')
 def hit(self,x,y):
  for h in reversed(self.hits):
   if (x-h[0])**2+(y-h[1])**2<=h[2]**2:return h
 def dismiss_popup(self,key=None):
  d=self.pop
  if d and d.winfo_exists():
   same=key is not None and getattr(d,'_trigger',None)==key
   d.destroy();return same
  return False
 def trigger_control(self,c,h):
  x,y,r,cb,_=h;
  if cb!=self.toggle_overlay:self.close_overlay()
  key=('left',str(c),round(x),round(y))
  if self.dismiss_popup(key):return
  self.popup_trigger=key;self.popup_anchor=(c.winfo_rootx()+x,c.winfo_rooty()+y,r)
  try:cb()
  finally:self.popup_trigger=None;self.popup_anchor=None
 def activation_hit(self,x,y):
  b=self.activation_button_rect
  return bool(b and not self.open and b[0]<=x<b[2] and b[1]<=y<b[3])
 def activation_tick(self):
  if self.closed:return
  value=activation.pending()
  if value!=self.activation_pending:self.activation_pending=value;self.draw_desktop()
  self.root.after(1500,self.activation_tick)
 def click(self,e):
  self.last_shell_press=getattr(e,"time",None)
  self.app_foreground=False;self.apply_visibility()
  if self.click_close(e,self.c):return
  if self.activation_hit(e.x,e.y):self.dismiss_popup();activation.launch();return
  h=self.hit(e.x,e.y)
  if h:self.trigger_control(self.c,h);return
  self.dismiss_popup()
  if self.open:self.set_open(False)
  else:
   item=self.desktop_at(e.x,e.y)
   if item:self.desktop_press(item,e)
   elif self.desktop_selected is not None:self.desktop_selected=None;self.draw_desktop()
 def set_open(self,v):
  if not v:
   if self.folder_id:self.page=self.folder_parent_page
   self.close_overlay();self.folder_id=None
  if self.open!=v:self.open=v;self.draw_desktop()
 def toggle_overlay(self):
  if self.overlay and self.overlay.winfo_exists():self.close_overlay();return
  if self.open:self.set_open(False);return
  self.dismiss_popup()
  # Separate shaped window: never raise the desktop surface over an application.
  self.overlay=tk.Toplevel(self.root);o=self.overlay;o.withdraw();o.overrideredirect(True);o.attributes('-topmost',True);o.title('Orion Bloom · Orion');o.configure(bg=BG)
  self.overlay_canvas=tk.Canvas(o,bg=BG,highlightthickness=0,bd=0);self.overlay_canvas.pack(fill='both',expand=True)
  self.overlay_opened=time.monotonic();self.overlay_background=None
  self.draw_overlay();self.apply_visibility()
 def close_overlay(self):
  if self.overlay and self.overlay.winfo_exists():
   self.overlay.destroy()
  self.overlay=None;self.overlay_canvas=None;self.overlay_refs=[];self.overlay_hits=[];self.overlay_targets=[];self.overlay_mask=None;self.overlay_background=None
  if not self.open and self.folder_id:self.folder_id=None;self.page=self.folder_parent_page
 def draw_overlay(self):
  o=self.overlay;c=self.overlay_canvas
  if not o or not o.winfo_exists():return
  s=self.scale;fw,fh=round(1672*s),round(941*s);cx=self.w/2;cy=self.h*.47;fx=round(cx-fw/2);fy=round(cy-447*s)
  art=self.bloom.resize((fw,fh),Image.Resampling.LANCZOS);mask=art.getchannel('A');bounds=mask.point(lambda n:255 if n>=24 else 0).getbbox()
  if not bounds:self.close_overlay();return
  # Include page arrows; the snapshot is used only to blend the flower's
  # translucent pixels. No screen data is written to disk.
  l,t,r,b=bounds;apps=self.bloom_apps();total=max(1,math.ceil(len(apps)/8));self.page=min(self.page,total-1);l=min(l,round(fw/2-380*s));r=max(r,round(fw/2+380*s));b=min(fh,max(b,round(795*s)));l=max(0,l);r=min(fw,r)
  w,h=r-l,b-t;gx=self.root.winfo_rootx()+fx+l;gy=self.root.winfo_rooty()+fy+t
  if self.overlay_background is None or self.overlay_background.size!=(w,h):
   try:self.overlay_background=ImageGrab.grab(bbox=(gx,gy,gx+w,gy+h)).convert('RGBA')
   except Exception:self.overlay_background=Image.new('RGBA',(w,h),BG)
  art=art.crop((l,t,r,b));self.overlay_hits=[];self.overlay_targets=[];self.overlay_refs=[];c.delete('all');self.spinner_spots=[v for v in self.spinner_spots if v[0] is not c]
  points=[(836,255),(972,311),(1028,447),(972,583),(836,639),(700,583),(644,447),(700,311)]
  def loc(x,y):return x*s-l,y*s-t
  for (px,py),a in zip(points,apps[self.page*8:self.page*8+8]):
   x,y=loc(px,py);self.bloom_tile(art,a,x,y,s,c,'overlay');self.overlay_hits.append((x,y,69*s,lambda a=a:self.open_app(a)));self.overlay_targets.append({'x':x,'y':y,'r':69*s,'app':a,'window':None,'dynamic':False})
  x,y=loc(836,447);self.bloom_middle(art,x,y,s);self.overlay_hits.append((x,y,95*s,self.bloom_center if self.folder_id else self.close_overlay))
  if total>1:
   for px,delta in ((836-350,-1),(836+350,1)):
    x,y=loc(px,447);side=max(20,round(57*s));tile=self.rounded(side,side);art.alpha_composite(tile,(round(x-side/2),round(y-side/2)));d=ImageDraw.Draw(art);q=9*s;d.line([(x-delta*q/2,y-q),(x+delta*q/2,y),(x-delta*q/2,y+q)],fill=FG,width=max(2,round(3*s)));self.overlay_hits.append((x,y,30*s,lambda d=delta:self.overlay_page(d)))
  if total>1:
   dr=ImageDraw.Draw(art);n=min(total,9);start=max(0,min(self.page-4,total-n));y=loc(836,771)[1]
   for j in range(n):
    x=loc(836+(j-(n-1)/2)*18,771)[0];r=max(2,4.5*s);dr.ellipse((x-r,y-r,x+r,y+r),fill=CYAN if start+j==self.page else '#4c649e')
    self.overlay_hits.append((x,y,10*s,lambda pg=start+j:self.overlay_go(pg)))
  self.overlay_mask=art.getchannel('A');self.overlay_rect=(gx,gy,w,h);base=self.overlay_background.copy();base.alpha_composite(art);self.put(c,base,0,0,w,h,self.overlay_refs)
  self.map_shaped(o,w,h,gx,gy,self.overlay_mask);
  o.lift();c.bind('<Button-1>',self.overlay_click);c.bind('<Button-3>',self.overlay_context);c.bind('<Button-4>',lambda e:self.overlay_page(-1));c.bind('<Button-5>',lambda e:self.overlay_page(1));c.bind('<Escape>',lambda e:self.bloom_center() if self.folder_id else self.close_overlay());c.bind('<Left>',lambda e:self.overlay_page(-1));c.bind('<Right>',lambda e:self.overlay_page(1));c.bind('<F5>',lambda e:self.refresh_apps());c.bind('<Motion>',lambda e:c.configure(cursor='hand2' if self.overlay_hit(e.x,e.y) else ''));c.focus_set()
 def overlay_go(self,pg):
  self.page=pg;self.draw_overlay()
 def overlay_page(self,d):
  self.page=(self.page+d)%max(1,math.ceil(len(self.bloom_apps())/8));self.draw_overlay()
 def overlay_hit(self,x,y):
  return next((v for v in reversed(self.overlay_hits) if (x-v[0])**2+(y-v[1])**2<=v[2]**2),None)
 def overlay_click(self,e):
  self.last_shell_press=getattr(e,"time",None)
  h=self.overlay_hit(e.x,e.y)
  self.dismiss_popup()
  if h:h[3]()
  else:self.close_overlay()
 def overlay_context(self,e):
  self.last_shell_press=getattr(e,"time",None)
  target=next((t for t in self.overlay_targets if (e.x-t['x'])**2+(e.y-t['y'])**2<=t['r']**2),None)
  if not target:self.dismiss_popup();return 'break'
  key=('overlay','right',target['app'].get('id'))
  if self.dismiss_popup(key):return 'break'
  self.popup_trigger=key
  try:self.app_context(e,target)
  finally:self.popup_trigger=None
  return 'break'
 def overlay_outside(self,point):
  if not self.overlay or not self.overlay.winfo_exists() or time.monotonic()-self.overlay_opened<.20:return
  x,y=point
  if self.pop and self.pop.winfo_exists():
   dx,dy,w,h=self.pop._popup_rect
   if dx<=x<dx+w and dy<=y<dy+h:return
  gx,gy,w,h=self.overlay_rect
  if gx<=x<gx+w and gy<=y<gy+h and self.overlay_mask.getpixel((x-gx,y-gy))>=96:return
  # The top logo's click handler toggles the overlay itself.
  canvas=self.dynamic_canvas if self.dynamic_canvas and self.dynamic_canvas.winfo_exists() else self.c
  controls=getattr(canvas,'_controls',[]) if canvas is not self.c else self.panelhits
  for cx,cy,r,cb,_ in controls:
   if cb==self.toggle_overlay and (x-canvas.winfo_rootx()-cx)**2+(y-canvas.winfo_rooty()-cy)**2<=r*r:return
  self.close_overlay()

 def go_page(self,n):
  self.page=n;self.draw_desktop()
 def paginate(self,n):
  if not self.open:return
  self.page=(self.page+n)%max(1,math.ceil(len(self.bloom_apps())/8));self.draw_desktop()
 def app_key(self,a):
  ident=a.get('id','')
  if ident=='orion-shell.desktop' or a.get('name','').casefold() in ('shell','orion shell'):return 'orion-shell.desktop'
  if ident in TERMINAL_IDS or a.get('icon') in ('utilities-terminal','xfce4-terminal','xterm','lxterminal'):return 'terminal'
  return ident or a.get('name','')
 def loading_icon(self,im,key):
  if key not in self.pending:return im
  im=im.copy();im.putalpha(im.getchannel('A').point(lambda v:int(v*.32)));return im
 def animate_pending(self):
  if self.closed:return
  self.spinner_angle=(self.spinner_angle+32)%360
  for c in {v[0] for v in self.spinner_spots if v[0].winfo_exists()}:c.delete('loading-spinner')
  for c,x,y,size,key,_ in self.spinner_spots:
   if key not in self.pending or not c.winfo_exists():continue
   r=max(6,size*.29);lw=max(2,int(size*.08));c.create_oval(x-r,y-r,x+r,y+r,outline='#50678f',width=lw,tags='loading-spinner');c.create_arc(x-r,y-r,x+r,y+r,start=self.spinner_angle,extent=105,style='arc',outline=CYAN,width=lw,tags='loading-spinner')
  self.root.after(100,self.animate_pending)
 def existing_window(self,a):
  key=self.app_key(a)
  return next((w for w in self.windows if key and (self.app_key(match_window(w,self.apps))==key or (a.get('id') and a['id'].removesuffix('.desktop').casefold() in {w['class'].casefold(),w['class'].split('.',1)[-1].casefold(),*w['class'].casefold().split('.')}))),None)
 def activate_window(self,w):
  self.set_open(False);self.async_call(lambda:run(['wmctrl','-ia',w['id']],2))
 def open_app(self,a):
  if 'folder' in a:self.enter_folder(a);return
  self.close_overlay()
  ident=a.get('id','')
  if re.fullmatch(r'orion-win-[a-f0-9]{24}\.desktop',ident):
   self.start_app(a,['/usr/bin/orion-windows','launch',ident.removesuffix('.desktop')]);return
  pkg=desktop_package(a.get('id',''))
  if pkg:self.start_app(a,[ANDROID_RUNTIME,'launch',pkg]);return
  v=HORIZON_BY_ID.get(a.get('id'))
  if v:self.launch_horizon(v);return
  if a.get('id')=='orion-shell.desktop' or a.get('name','').casefold() in ('shell','orion shell'):
   exe=shutil.which('orion-shell')
   if exe:self.start_app(a,[exe])
   else:self.error('Shell non installata.')
   return
  if a.get('id')=='orion-files.desktop':self.start_app(a,['/usr/bin/orion-files']);return
  if a.get('id')=='orion-settings.desktop':self.start_app(a,['/usr/bin/orion-settings']);return
  if a.get('id')=='orion-installer.desktop':self.start_app(a,['/usr/bin/orion-installer']);return
  if a.get('id')=='orion-os-installer.desktop':self.start_app(a,['/usr/bin/orion-os-installer']);return
  self.start_app(a,['gio','launch',a['file']])
 def refresh_apps(self):
  def done(r,e):
   if e is None and r is not None:
    self.apps,self.system_icon_theme=r;theme_index.cache_clear();self.iconcache.clear();self.dynamic_signature=None;self.page=0;self.draw_desktop()
    if self.overlay and self.overlay.winfo_exists():self.draw_overlay()
  self.async_call(lambda:(apps_scan(),selected_theme()),done)
 def launch_horizon(self,v):
  if not executable(v['exe']):self.error(v['name']+' non installato o launcher non eseguibile. Installa il pacchetto '+v['icon']+' tramite APT.');return
  self.start_app(v,[v['exe']])
 def start_app(self,a,args):
  key=self.app_key(a)
  if key in self.pending:return
  existing=self.existing_window(a)
  if existing:self.activate_window(existing);return
  logdir=CONF/'logs';logdir.mkdir(mode=0o700,exist_ok=True);log=logdir/(re.sub(r'[^a-zA-Z0-9._-]','_',key)+'.log')
  try:
   env=os.environ.copy()
   if key in ('orionweb.desktop','horizon-store.desktop','orion-settings.desktop','orion-installer.desktop','orion-os-installer.desktop','orion-files.desktop','orion-calendar.desktop','orion-meteo.desktop'):
    # Debian Qt and Aura's bundled Qt must never share plugin or Python paths.
    for k in ('QT_PLUGIN_PATH','QT_QPA_PLATFORM_PLUGIN_PATH','QML2_IMPORT_PATH','QML_IMPORT_PATH','PYTHONHOME','PYTHONPATH','LD_LIBRARY_PATH','QTWEBENGINEPROCESS_PATH','QTWEBENGINE_RESOURCES_PATH','QTWEBENGINE_LOCALES_PATH'):
     env.pop(k,None)
    env['QT_QPA_PLATFORM']='xcb'
   with log.open('wb') as f:proc=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT,start_new_session=True,env=env,cwd=str(Path.home()))
  except OSError as e:self.error('Impossibile avviare '+a['name']+': '+str(e));return
  self.pending[key]={'app':a,'proc':proc,'started':time.monotonic(),'log':log,'before':{w['id'] for w in self.windows}};self.draw_desktop()
 def resolve_pending(self):
  now=time.monotonic();changed=False;opened=False
  for key,state in list(self.pending.items()):
   win=self.existing_window(state['app']);rc=state['proc'].poll()
   if win is None:
    for w in self.windows:
     if w['id'] in state['before']:continue
     try:
      if int(w.get('pid',0))>0 and (int(w['pid'])==state['proc'].pid or os.getpgid(int(w['pid']))==state['proc'].pid):win=w;break
     except (OSError,ValueError,TypeError):pass
   if win or (rc==0 and key in ('orion-settings.desktop','orion-installer.desktop','orion-os-installer.desktop','orion-files.desktop')):
    del self.pending[key];changed=True;opened=True
   elif rc not in (None,0) or now-state['started']>(260 if desktop_package(state['app'].get('id','')) else 90):
    del self.pending[key];changed=True
    if rc not in (None,0):msg=state['app']['name']+' · avvio non riuscito (codice '+str(rc)+').'
    else:msg=state['app']['name']+' · nessuna finestra riconosciuta entro 90 secondi. Controlla se è già in esecuzione.'
    try:
     with state['log'].open('rb') as f:
      f.seek(0,2);f.seek(max(0,f.tell()-4096));detail=f.read().decode(errors='replace').strip()
    except OSError:detail=''
    if detail:
     detail=re.sub(r'http://127\.0\.0\.1:43822/[0-9a-f]{48}/','[URL locale]',detail)
     msg+=' '+detail[-650:]
    self.notifications.insert(0,('Avvio applicazioni',msg+' Log: '+str(state['log']),time.time()));self.notifications=self.notifications[:100]
    if key in ('orionweb.desktop','horizon-store.desktop') and rc not in (None,0):
     self.root.after(10,lambda m=msg:self.error(m))
  if changed:
   if opened:self.open=False
   self.draw_desktop()
 def quick(self,key):
  if key in HORIZON_APPS:self.launch_horizon(HORIZON_APPS[key]);return
  a=next((x for x in self.apps if x['id']=='orion-shell.desktop' or x.get('name','').casefold() in ('shell','orion shell')),dict(SHELL_APP))
  exe=shutil.which('orion-shell')
  if exe:self.start_app(a,[exe]);return
  self.error('Shell non installata: installa Orion Shell 1.3.0 o successiva.')
 def fitted(self,im,size):
  # Crop transparent padding, preserve aspect ratio and center the visible ink.
  im=im.convert('RGBA');alpha=im.getchannel('A');bounds=alpha.point(lambda x:255 if x>20 else 0).getbbox()
  if bounds:im=im.crop(bounds)
  im.thumbnail((size,size),Image.Resampling.LANCZOS)
  result=Image.new('RGBA',(size,size));result.alpha_composite(im,((size-im.width)//2,(size-im.height)//2));return result
 def rounded(self,w,h):
  w=max(12,w);h=max(12,h);key=(w,h)
  if key in self.skin_cache:return self.skin_cache[key].copy()
  z=3;W=w*z;H=h*z;rad=min(W,H)//2-3
  mask=Image.new('L',(W,H));ImageDraw.Draw(mask).rounded_rectangle((3,3,W-4,H-4),radius=rad,fill=255)
  im=Image.new('RGBA',(W,H));d=ImageDraw.Draw(im)
  for y in range(H):
   t=y/H;shine=max(0,1-t*6);low=max(0,(t-.67)*3.0);d.line((0,y,W,y),fill=(int(5+35*shine+7*low),int(11+43*shine+16*low),int(32+70*shine+45*low),255))
  im.putalpha(mask)
  for cx,col in [(W*.22,(34,171,255)),(W*.78,(159,69,255))]:
   r=Image.new('RGBA',(W,H));rr=ImageDraw.Draw(r);rr.ellipse((cx-W*.29,H*.73,cx+W*.29,H*1.05),fill=(*col,150));r=r.filter(ImageFilter.GaussianBlur(max(4,H*.09)));r.putalpha(Image.composite(r.getchannel('A'),Image.new('L',(W,H)),mask));im=Image.alpha_composite(im,r)
  rim=Image.new('RGBA',(W,H));rd=ImageDraw.Draw(rim);rd.rounded_rectangle((4,4,W-5,H-5),radius=rad,outline='#7c9bd6',width=5);rd.rounded_rectangle((7,7,W-8,H-8),radius=max(1,rad-3),outline='#344d83',width=2)
  # Color the perimeter continuously, rather than adding a square glow around the panel.
  ring=Image.new('L',(W,H));ImageDraw.Draw(ring).rounded_rectangle((4,4,W-5,H-5),radius=rad,outline=255,width=6)
  highlight=Image.new('RGBA',(W,H));hd=ImageDraw.Draw(highlight)
  for xx in range(W):
   t=xx/max(1,W-1);col=(int(88+100*t),int(212-63*t),255,255);hd.line((xx,0,xx,H),fill=col)
  highlight.putalpha(ring);halo=highlight.filter(ImageFilter.GaussianBlur(6));halo.putalpha(Image.composite(halo.getchannel('A'),Image.new('L',(W,H)),mask));im=Image.alpha_composite(im,halo);rim=Image.alpha_composite(rim,highlight)
  im=Image.alpha_composite(im,rim);im.putalpha(mask);result=im.resize((w,h),Image.Resampling.LANCZOS)
  if len(self.skin_cache)>48:self.skin_cache.clear()
  self.skin_cache[key]=result;return result.copy()
 def assistant_tick(self):
  if self.closed:return
  live=False
  try:
   marker=Path(os.environ['XDG_RUNTIME_DIR'])/('orion-ai-mic-'+re.sub('[^0-9a-z]','',os.getenv('DISPLAY','wayland'))[:20])
   if marker.is_file() and not marker.is_symlink() and marker.stat().st_uid==os.getuid():
    pid=int(marker.read_text())
    if pid>0:os.kill(pid,0);live=True
  except (OSError,ValueError,KeyError):pass
  if self.assistant_live!=live:
   self.assistant_live=live;self.dynamic_signature=None;self.draw_panels()
  self.root.after(750,self.assistant_tick)
 def assistant(self):
  try:
   from orion_assist import show
   anchor=getattr(self,'assistant_anchor',None)
   show('Desktop',anchor=anchor,toggle=True)
  except (ImportError,OSError):messagebox.showinfo('Orion AI','Orion AI non è disponibile. Controlla gli aggiornamenti in Horizon Store.')
 def panel(self,kind,x,y,w,h):
  x,y,w,h=map(int,(x,y,w,h));w=max(12,w);h=max(12,h);skin=self.rounded(w,h)
  if kind=='Dynamic Panel':
   # One X11 surface. The two shapes have a transparent, click-through gap.
   w+=self.ai_gap+h
   full=Image.new('RGBA',(w,h))
   full.alpha_composite(skin)
   full.alpha_composite(self.rounded(h,h),(w-h,0))
   skin=full
  if self.preview or kind!='Dynamic Panel':
   # Explicit alpha composition: Tk's canvas photo blending can leave dark corner blocks.
   bg=self.backdrop.crop((x,y,x+w,y+h)).convert('RGBA');bg.alpha_composite(skin)
   self.panelimages[kind]=(bg,x,y,self.c);return self.c,x,y
  if self.dynamic is None or not self.dynamic.winfo_exists():
   win=tk.Toplevel(self.root);win.title('Orion '+kind);win.withdraw();win.overrideredirect(True);win.attributes('-topmost',True);win.configure(bg='#071229')
   try:win.attributes('-type','dock')
   except tk.TclError:pass
   c=tk.Canvas(win,width=w,height=h,bg='#071229',highlightthickness=0,bd=0);c.pack(fill='both',expand=True);self.panels=[win];self.dynamic=win;self.dynamic_canvas=c;self.dynamic_visible=False
  else:win=self.dynamic;c=self.dynamic_canvas
  rect=(x+self.root.winfo_rootx(),y+self.root.winfo_rooty(),w,h);self.dynamic_geometry_changed=getattr(self,'dynamic_rect',None)!=rect
  if self.dynamic_geometry_changed:win.geometry(f'{w}x{h}{rect[0]:+d}{rect[1]:+d}');c.configure(width=w,height=h)
  self.dynamic_rect=rect;c._controls=[];self.panelimages[kind]=(skin,0,0,c);return c,0,0
 def map_shaped(self,win,w,h,x,y,alpha):
  # The X11 wrapper is created on first map. Create it outside the visible
  # screen, apply both shape masks, then move it into place in one operation.
  # Do not rely on compositor opacity (not all X11 servers honor it).
  if not win.winfo_ismapped():
   off=win.winfo_screenwidth()+max(64,w)
   win.geometry(f'{w}x{h}+{off}+{win.winfo_screenheight()+64}')
   win.update_idletasks();win.deiconify();win.update_idletasks()
  else:win.update_idletasks()
  try:self.shape_window(win,w,h,alpha)
  except Exception as e:print('Orion shape:',repr(e),file=sys.stderr)
  win.geometry(f'{w}x{h}{x:+d}{y:+d}');win.update_idletasks()
 def shape_window(self,win,w,h,alpha):
  # Shape both Tk client and its actual X11 wrapper, otherwise the wrapper is still rectangular.
  import ctypes as C,ctypes.util
  X=C.CDLL(ctypes.util.find_library('X11'));E=C.CDLL(ctypes.util.find_library('Xext'));X.XOpenDisplay.argtypes=[C.c_char_p];X.XOpenDisplay.restype=C.c_void_p;d=X.XOpenDisplay(None)
  if not d:raise RuntimeError('X11 non disponibile')
  class Rect(C.Structure):_fields_=[('x',C.c_short),('y',C.c_short),('width',C.c_ushort),('height',C.c_ushort)]
  E.XShapeCombineRectangles.argtypes=[C.c_void_p,C.c_ulong,C.c_int,C.c_int,C.c_int,C.POINTER(Rect),C.c_int,C.c_int,C.c_int];X.XCloseDisplay.argtypes=[C.c_void_p];X.XSync.argtypes=[C.c_void_p,C.c_int]
  X.XQueryTree.argtypes=[C.c_void_p,C.c_ulong,C.POINTER(C.c_ulong),C.POINTER(C.c_ulong),C.POINTER(C.POINTER(C.c_ulong)),C.POINTER(C.c_uint)];X.XFree.argtypes=[C.c_void_p]
  # The window may disappear between Tk and the second X connection.
  ERR=C.CFUNCTYPE(C.c_int,C.c_void_p,C.c_void_p);handler=ERR(lambda *_:0)
  X.XSetErrorHandler.argtypes=[C.c_void_p];X.XSetErrorHandler.restype=C.c_void_p;old_handler=X.XSetErrorHandler(C.cast(handler,C.c_void_p))
  try:
   rects=[]
   # Preserve transparent gaps between petals, not merely the row bounds.
   mask=alpha.point(lambda n:255 if n>=96 else 0).tobytes()
   import re as _re
   for y in range(h):
    for match in _re.finditer(b'\xff+',mask[y*w:(y+1)*w]):
     rects.append(Rect(match.start(),y,match.end()-match.start(),1))
   ar=(Rect*len(rects))(*rects);wid=win.winfo_id();ids=[wid];root=C.c_ulong();parent=C.c_ulong();children=C.POINTER(C.c_ulong)();n=C.c_uint()
   if X.XQueryTree(d,wid,C.byref(root),C.byref(parent),C.byref(children),C.byref(n)):
    if children:X.XFree(children)
    if parent.value and parent.value!=root.value:ids.append(parent.value)
   for wid in ids:
    for kind in (0,2):E.XShapeCombineRectangles(d,wid,kind,0,0,ar,len(rects),0,0)
   X.XSync(d,0)
  finally:
   X.XSync(d,0);X.XCloseDisplay(d);X.XSetErrorHandler(old_handler)
 def finish_panel(self,kind):
  im,x,y,c=self.panelimages[kind]
  if c is self.c:self.put(c,im,x,y,im.width,im.height,self.panelrefs)
  else:
   win=c.winfo_toplevel();photo=self.pix(im,(im.width,im.height));old_refs=self.dynamic_refs
   if hasattr(c,'_background'):c.itemconfigure(c._background,image=photo);c.delete('panel-text')
   else:c._background=c.create_image(0,0,image=photo,anchor='nw')
   self.dynamic_refs=[photo];self.dynamic_alpha=im.getchannel('A')
   if self.dynamic_visible and self.dynamic_geometry_changed:
    win.update_idletasks()
    try:self.shape_window(win,im.width,im.height,self.dynamic_alpha)
    except Exception:pass
   self.apply_visibility()
 def control(self,c,x,y,label,callback,tooltip='',asset=None,sz=42,hit_radius=None,quick_icon=False):
  sz=max(8 if hit_radius is not None else 16,int(sz*self.scale));im,ox,oy,_=next(reversed(self.panelimages.values()));px=int(round(x-ox));py=int(round(y-oy))
  if asset:
   v=next((a for a in HORIZON_APPS.values() if a['asset']==asset),None)
   path=A/('quick-'+asset+'.png') if quick_icon and asset in ('browser','store','music','terminal') else branded_icon(v) if v else A/(asset+'.png')
   ic=self.fitted(Image.open(A/'orb.png' if asset=='logo' else path),sz)
  elif isinstance(label,dict):ic=self.fitted(self.icon(label,sz),sz)
  else:ic=None
  key=self.app_key(label) if isinstance(label,dict) else self.app_key(v) if asset and v else 'orion-shell.desktop' if asset=='terminal' else ''
  if ic:
   ic=self.loading_icon(ic,key);im.alpha_composite(ic,(px-sz//2,py-sz//2))
   if key:self.spinner_spots.append((c,x,y,sz,key,'panel'))
  if c is self.c:self.hits.append((x,y,hit_radius if hit_radius is not None else max(sz*.76,12),callback,tooltip))
  else:
   controls=getattr(c,'_controls',[]);controls.append((x,y,hit_radius if hit_radius is not None else max(sz*.7,12),callback,tooltip));c._controls=controls
   c.bind('<Button-1>',lambda e:self.panel_click(e,c));c.bind('<Motion>',lambda e:self.panel_hover(e,c));c.bind('<Leave>',lambda e:self.root.after(220,lambda:self.thumbnail_leave(c)));c.bind('<Button-3>',self.context);c.bind('<Button-2>',lambda e:self.middle_close(e,c))
  return None if ic else (x,y,label)
 def panel_click(self,e,c):
  self.last_shell_press=getattr(e,"time",None)
  if self.click_close(e,c):return
  for h in c._controls:
   x,y,r,cb,t=h
   if (e.x-x)**2+(e.y-y)**2<r*r:self.trigger_control(c,h);return
  self.dismiss_popup()
 def draw_panels(self):
  if not self.w:return
  if True:
   for item in self.c.find_withtag("panel"):self.c.delete(item)
   self.hits=[h for h in self.hits if h not in getattr(self,"panelhits",[])];before=set(self.c.find_all());n_before=len(self.hits)
  self.spinner_spots=[v for v in self.spinner_spots if not (v[0] is self.c and v[5]=='panel')]
  self.panel_apps[self.c]=[];self.clear_panel_hover(self.c) if self.hover_since and self.hover_since[0] is self.c else None;self.panelrefs=[];self.panelimages={};s=self.scale*max(.64,min(1.0,float(prefs.get("bubble_scale",.82))));w=self.w;h=self.h
  targets={}
  def create(k,x,y,ww,hh,items):
   c,ox,oy=self.panel(k,x,y,ww,hh);ww=int(ww);hh=int(hh);labels=[]
   if k=='Dynamic Panel' and c is not self.c:self.panel_apps[c]=[];self.clear_panel_hover(c)
   for j,(label,cb,tip,asset) in enumerate(items):
    # The media group always occupies exactly three ordinary cells. Track
    # metadata changes neither the panel width nor any application position.
    weights=[3 if k=='Dynamic Panel' and q[3]=='media' else 1.8 if q[3]=='clock-widget' else .85 if q[3]=='weather-widget' else 1 for q in items]
    pad_l,pad_r=(max(5,round(7.6*s)),max(3,round(3.8*s))) if k=='Dynamic Panel' else (0,0)
    unit=max(1,ww-pad_l-pad_r)/sum(weights);cell=unit*weights[j];left=ox+pad_l+sum(weights[:j])*unit;pos=left+cell/2
    if k=='Dynamic Panel' and asset in ('clock-widget','weather-widget'):
     cy=oy+hh/2;self.control(c,pos,cy,'',cb,tip,None,sz=20,hit_radius=max(6,min(cell*.49,hh*.48)))
     if asset=='clock-widget':
      pm=self.panelimages[k][0];px=int(left-ox);ImageDraw.Draw(pm).line((px,int(hh*.23),px,int(hh*.77)),fill='#605080',width=1)
      self.organizer_date_format='%d/%m/%Y' if cell>=61 else '%d/%m';fs=max(9,min(int(16*s),int(cell/3.5)));small=max(7,min(int(9*s),int(cell/5.5)));labels.append((pos,cy-hh*.13,dt.datetime.now().strftime('%H:%M'),'center',tkfont.Font(family='Sans',size=fs,weight='bold'),'#f5f2ff','bold'));labels.append((pos,cy+hh*.21,dt.datetime.now().strftime(self.organizer_date_format),'center',tkfont.Font(family='Sans',size=small),'#c4b8ec','normal'))
     else:
      d=(self.organizer_weather or {}).get('data',{}).get('current',{});size=max(12,min(int(31*s),int(cell*.8),int(hh*.68)));ic=weather_image(d.get('weather_code'),d.get('is_day',1),size,d.get('wind_speed_10m'));self.panelimages[k][0].alpha_composite(ic,(int(pos-ox-size/2),int(cy-oy-size/2)))
     continue
    if k=='Dynamic Panel' and asset=='media':
     # Keep all three transport controls on the optical centerline of the
     # existing media zone, leaving breathing room above and below them.
     cy=oy+hh/2
     radius=max(4,min(unit*.40,hh*.34))
     for i,(act,ico,tooltip) in enumerate((('previous','previous','Precedente'),('play-pause','pause' if self.playing else 'play','Riproduci / pausa'),('next','next','Successivo'))):
      iconpx=max(8,min(int((32 if i==1 else 24)*s),int(unit*.72),int(hh*(.54 if i==1 else .42))))
      self.control(c,left+unit*(i+.5),cy,'',lambda a=act:self.media(a),tooltip,ico,sz=iconpx/self.scale,hit_radius=radius)
     continue
    if k=='Dynamic Panel':
     iconpx=max(8,min(int((40 if asset=='logo' else 33)*s),int(hh*.70),int(unit*.76)))
     res=self.control(c,pos,oy+hh/2,label,cb,tip,asset,sz=iconpx/self.scale,hit_radius=max(4,min(unit*.45,hh*.43)))
    else:
     res=self.control(c,pos,oy+hh/2,label,cb,tip,asset,sz=min(53 if k in ('Essentials','Tools') else (42 if asset=='logo' else 35),hh/s-18,unit/s-12)*s/self.scale,quick_icon=k in ('Essentials','Tools'))
    app=label if isinstance(label,dict) else HORIZON_APPS.get({'browser':'browser','store':'store','music':'music'}.get(asset,''))
    if asset=='terminal':app=next((a for a in self.apps if a['id']=='orion-shell.desktop' or a.get('name','').casefold() in ('shell','orion shell')),dict(SHELL_APP))
    if asset=='logo':app=None
    if app is not None:self.panel_apps.setdefault(c,[]).append({'x':pos,'y':oy+hh/2,'r':max(4,min(unit*.46,hh*.44)),'app':app,'window':targets.get(cb),'dynamic':k=='Dynamic Panel'})
    if res:labels.append((*res,'center',12,CYAN,'bold'))
    if k=='Dynamic Panel' and isinstance(label,dict) and any(match_window(win,self.apps).get('id',None)==label.get('id',None) and label.get('id') or win['name']==tip for win in self.windows):
     pm=self.panelimages[k][0];px=int(pos-ox);py=int(hh*.86);ImageDraw.Draw(pm).rounded_rectangle((px-4,py-1,px+4,py+1),radius=1,fill='#8deaff')
   if k in ('Essentials','Tools'):
    panelim=self.panelimages[k][0];dd=ImageDraw.Draw(panelim);dd.line((ww//2,int(hh*.25),ww//2,int(hh*.75)),fill=(97,127,190,255),width=max(1,int(s)))
   if k=='Dynamic Panel':
    cx=ox+ww+self.ai_gap+hh/2;cy=oy+hh/2
    self.assistant_anchor=[int(self.root.winfo_rootx()+(w+ww)/2+self.ai_gap+hh/2),int(self.root.winfo_rooty()+y+hh)]
    self.control(c,cx,cy,'',self.assistant,'Orion AI · Apri o nascondi','orion-ai',sz=hh*.76/self.scale,hit_radius=hh*.50)
    if self.assistant_live:
     px=int(cx-ox+hh*.28);py=int(cy-oy+hh*.25);r=max(3,int(hh*.1))
     ImageDraw.Draw(self.panelimages[k][0]).ellipse((px-r,py-r,px+r,py+r),fill='#61ffbc',outline='#001c37',width=1)
   self.finish_panel(k)
   for x,y,label,anchor,fs,color,weight in labels:
    item=c.create_text(x,y,text=label,fill=color,font=fs,anchor=anchor) if isinstance(fs,tkfont.Font) else self.text(c,x,y,label,fs*s/self.scale,color,anchor=anchor,weight=weight)
    if c is not self.c:c.addtag_withtag('panel-text',item)
    if isinstance(fs,tkfont.Font):
     if c is self.c:self.panelrefs.append(fs)
     else:self.dynamic_refs.append(fs)
   if k=='Dynamic Panel' and len(labels)>=2:
    # Clock labels are the final two text items, after the optional overflow label.
    ids=c.find_withtag('panel-text') if c is not self.c else [i for i in c.find_all() if c.type(i)=='text'];self.organizer_clock=(c,ids[-2],ids[-1])
   return c,ox,oy
  create('Notifiche',48*s,20*s,59*s,59*s,[('',self.show_notifications,'Notifiche','bell')])
  c,ox,oy=self.panel('Ping',128*s,20*s,150*s,59*s)
  self.control(c,ox+32*s,oy+29.5*s,'',self.network,'Monitor ping · '+self.ping,'ping',sz=30*s/self.scale)
  # The entire pill (including the measured value) opens the network popup.
  for dx in (30,75,120):
   hit=(ox+dx*s,oy+29.5*s,29.5*s,self.network,'Monitor ping · '+self.ping)
   if c is self.c:self.hits.append(hit)
   else:c._controls.append(hit)
  self.finish_panel('Ping')
  value=self.ping if self.ping!='—' else '— ms'
  self.text(c,ox+92*s,oy+29.5*s,value,15*s/self.scale,CYAN if self.ping!='—' else '#91acd0',weight='bold')
  create('Audio',w-260*s,20*s,59*s,59*s,[('',self.audio,'Audio','audio')]);create('Rete',w-183*s,20*s,59*s,59*s,[('',self.network,'Rete','wifi')]);create('Bluetooth',w-106*s,20*s,59*s,59*s,[('',self.bluetooth,'Bluetooth','bluetooth')]);
  # Centre the actual visible group, even after the seasonal launcher disappears.
  shortcuts=[]
  if shutil.which('orion-play'):shortcuts.append(('OrionPlay',lambda:launch(['orion-play']),'Xbox Cloud Gaming','orion-play'))
  shortcuts.append(('Power',self.power_menu,'Alimentazione','power'))
  if seasonal_tracker() and shutil.which('orion-santa'):shortcuts.append(('Santa Tracker',lambda:launch(['orion-santa']),'Horizon Santa Tracker · stagionale','orion-santa'))
  if shutil.which('orionplay-ps'):shortcuts.append(('OrionPlay PS',lambda:launch(['orionplay-ps']),'OrionPlay PS','orion-play-ps'))
  for i,(name,callback,tip,asset) in enumerate(shortcuts):
   x=w/2+(i-(len(shortcuts)-1)/2)*72*s-29.5*s
   create(name,x,h-101*s,59*s,59*s,[('',callback,tip,asset)])
  self.seasonal_signature=(seasonal_tracker(),bool(shutil.which('orion-play')),bool(shutil.which('orion-santa')),bool(shutil.which('orionplay-ps')))
  create('Essentials',48*s,h-136*s,237*s,94*s,[('',lambda:self.quick('browser'),'OrionWeb','browser'),('',lambda:self.quick('store'),'Horizon Store','store')]);create('Tools',w-285*s,h-136*s,237*s,94*s,[('',lambda:self.quick('music'),'Aura Music','music'),('',lambda:self.quick('terminal'),'Shell','terminal')]);
  items=[('',self.toggle_overlay,'Menu applicazioni','logo'),('',self.media_popup,'Lettore multimediale','media'),('',self.workspaces,'Desktop virtuali','windows')]
  # Pinned entries and actual EWMH windows are independent.
  by={a['id']:a for a in self.apps+app_folders.flatten(self.apps)}
  for p in prefs.get('pins',[])[:5]:
   if p in by:
    existing=next((x for x in self.windows if match_window(x,self.apps).get('id')==p),None)
    if existing is None:items.append((by[p],lambda a=by[p]:self.open_app(a),'Fissata: '+by[p]['name'],None))
  for x in self.windows[:5]:
   if x.get('name')=='Orion AI · Assistente':continue
   a=match_window(x,self.apps);cb=lambda x=x:self.activate_window(x);targets[cb]=x;items.append((a,cb,x['name'],None))
  if len(self.windows)>5:items.append(('…',self.workspaces,'Tutte le finestre',None))
  # Reserve a safe symmetric gap from the closest side bubble (Ping ends
  # at 278*s). The old idle width is retained, independently of playback.
  # Fit running apps into the available width; reserve the two trailing cells.
  self.ai_gap=max(6,round(13*s))
  available=max(12,min(w-2*max(290*s,270*s+self.ai_gap+int(62*s)),w*.66));limit=max(3,int(available/max(26,38*s)-4.65))
  if len(items)>limit:items=items[:max(3,limit-1)]+[('…',self.workspaces,'Tutte le finestre',None)]
  items.extend([('',self.clock_popup,'Data e ora','clock-widget'),('',self.weather_popup,'Meteo','weather-widget')])
  ww=max(12,int(min(available,max(465*s,(len(items)+2.65)*53*s))))
  signature=(w,h,s,tuple((label.get('id',label.get('icon','')) if isinstance(label,dict) else label,tip,asset) for label,cb,tip,asset in items),tuple((x['id'],x.get('native_icon','')) for x in self.windows[:5]),tuple(sorted(self.pending)),self.playing,((self.organizer_weather or {}).get('data',{}).get('current',{}).get('weather_code')),((self.organizer_weather or {}).get('data',{}).get('current',{}).get('is_day')),((self.organizer_weather or {}).get('data',{}).get('current',{}).get('wind_speed_10m') or 0)>=40)
  if self.preview or self.dynamic is None or not self.dynamic.winfo_exists() or signature!=self.dynamic_signature:
   self.spinner_spots=[v for v in self.spinner_spots if v[0] is not self.dynamic_canvas];create('Dynamic Panel',(w-ww)/2,12*s,ww,62*s,items);self.dynamic_signature=signature
  if self.notifications and not self.focus:
   # Count is reflected in the notification dialog; show a real badge on the independent top panel.
   bx,by,r=100*s,25*s,10*s;self.c.create_oval(bx-r,by-r,bx+r,by+r,fill='#247ce6',outline='#9ad7ff');self.text(self.c,bx,by,str(min(99,len(self.notifications))),10*s/self.scale,FG,weight='bold')
  for item in set(self.c.find_all())-before:self.c.addtag_withtag('panel',item)
  self.panelhits=self.hits[n_before:]
 def apply_visibility(self):
  if self.preview or not self.dynamic or not self.dynamic.winfo_exists() or not hasattr(self,'dynamic_rect'):return
  x,y,w,h=self.dynamic_rect;px,py=self.root.winfo_pointerxy();now=time.monotonic()
  if x-12<=px<=x+w+12 and (self.root.winfo_rooty()<=py<=self.root.winfo_rooty()+8 or self.dynamic_visible and y-5<=py<=y+h+12):self.last_edge=now
  want=bool(self.overlay and self.overlay.winfo_exists()) or not self.app_foreground or (now-self.last_edge<.55) or bool(self.pop and self.pop.winfo_exists() and (getattr(self.pop,'_from_panel',False) or getattr(self.pop,'_desktop_popup',False)))
  if self.thumbnail and self.thumbnail.winfo_exists():want=True
  if want!=self.dynamic_visible or want!=bool(self.dynamic.winfo_ismapped()):
   if want:
    self.map_shaped(self.dynamic,w,h,x,y,self.dynamic_alpha)
    self.dynamic.attributes('-topmost',True);self.dynamic.lift()
   else:self.dynamic.withdraw()
   self.dynamic_visible=want
 def visibility_tick(self):
  if self.closed:return
  try:
   if not self.preview:
    self.apply_visibility();now=time.monotonic()
    if now>=self.next_active and not self.active_pending:
     self.active_pending=True;self.next_active=now+.25
     def collect():
      rc,raw,_=run(['xprop','-root','_NET_ACTIVE_WINDOW'],1)
      if rc:return None
      m=re.search(r'0x[0-9a-fA-F]+',raw)
      if not m or int(m.group(0),16)==0:return False
      wid=m.group(0);rc,prop,_=run(['xprop','-id',wid,'_NET_WM_WINDOW_TYPE','_NET_WM_STATE','_NET_WM_NAME','WM_NAME','_NET_WM_PID'],1)
      if rc:return None
      if '_NET_WM_WINDOW_TYPE_DESKTOP' in prop or 'Orion Desktop · S.B Horizon' in prop or '_NET_WM_STATE_HIDDEN' in prop:return False
      if 'Orion Dynamic Panel' in prop or (' · Orion"' in prop and re.search(r'_NET_WM_PID[^=]*=\s*'+str(os.getpid())+r'\b',prop)):return None
      return True
     def done(r,e):
      self.active_pending=False
      if e is None and r is not None:self.app_foreground=bool(r);self.apply_visibility()
     self.async_call(collect,done)
  except Exception as e:print('Orion visibility:',repr(e),file=sys.stderr)
  finally:
   if not self.closed:self.root.after(100,self.visibility_tick)
 def context(self,e):
  self.last_shell_press=getattr(e,"time",None)
  c=getattr(e,'widget',self.c);target=self.panel_target(c,e.x,e.y)
  if c is self.c and (e.x-self.w/2)**2+(e.y-self.h*.47)**2<=(95*self.scale)**2:
   self.dismiss_popup();return 'break'
  if c is self.c and self.open and not target:
   target=next((t for t in self.bloom_targets if (e.x-t['x'])**2+(e.y-t['y'])**2<=t['r']**2),None)
  item=None if c is not self.c or self.open or self.hit(e.x,e.y) else self.desktop_at(e.x,e.y)
  if target:key=('right','app',target['app'].get('id',target['app'].get('name')),target['window']['id'] if target['window'] else None,round(target['x']),round(target['y']))
  elif item:key=('right','file',item[0])
  else:
   controls=c._controls if c is not self.c else self.panelhits
   hit=next((v for v in controls if (e.x-v[0])**2+(e.y-v[1])**2<=v[2]**2),None)
   key=('right','control',str(c),round(hit[0]),round(hit[1])) if hit else ('right','desktop')
  if self.dismiss_popup(key):return 'break'
  self.popup_trigger=key
  try:
   if target:self.clear_panel_hover(c);self.app_context(e,target);return 'break'
   if c is self.c:self.app_foreground=False;self.apply_visibility()
   if item:self.file_context(e,item);return 'break'
   if hit:
    d,b=self.dialog(hit[4] or 'Controllo Orion','',width=280,height=180,position=(e.x_root,e.y_root));self.button(b,'Apri controllo',lambda:(d.destroy(),hit[3]())).pack(fill='x');return 'break'
   if c is not self.c or self.open:return 'break'
   d,b=self.dialog('Desktop Horizon','Personalizza la tua postazione',width=380,height=620,position=(e.x_root,e.y_root))
   self.button(b,'Organizza icone desktop',lambda:self.desktop_context(e)).pack(fill='x',pady=2)
   self.button(b,'Apri cartella Desktop',lambda:(d.destroy(),self.open_desktop_path(self.desktop_dir))).pack(fill='x',pady=2)
   for name,cb in [('Cambia sfondo',self.change_wallpaper),('Personalizzazione',self.personalization),('Cerca applicazioni',self.search),('Impostazioni Orion',self.settings),('Monitor di sistema',self.performance),('Apri file',lambda:first(['orion-files',str(Path.home())],['thunar'],['xdg-open',str(Path.home())])),('Blocca schermo',self.lock),('Termina sessione',self.exit)]:
    self.button(b,name,lambda cb=cb:(d.destroy(),cb())).pack(fill='x',pady=2)
   return 'break'
  finally:self.popup_trigger=None
 def popup_click_tick(self):
  if self.closed:return
  try:
   point=self.click_monitor.poll() if self.click_monitor else None
   if messagebox.active(self.root):return
   if not self.preview and getattr(self.click_monitor,'super_tapped',False) and self.w>0 and self.h>0:self.toggle_overlay()
   stamp=getattr(self.click_monitor,'last_event_time',None)
   if stamp is not None and self.last_shell_press is not None and stamp==self.last_shell_press:point=None
   if point:self.overlay_outside(point)
   d=self.pop
   if point and d and d.winfo_exists() and not getattr(d,'_modal_child',False) and time.monotonic()-getattr(d,'_opened_at',0)>.16:
    x,y=point;dx,dy,w,h=d._popup_rect
    if not (dx<=x<dx+w and dy<=y<dy+h):
     # Let Tk's own handler see the same-click trigger before outside dismissal.
     self.root.after(110,lambda d=d:d.destroy() if self.pop is d and d.winfo_exists() and not getattr(d,'_modal_child',False) else None)
  except (tk.TclError,OSError):pass
  finally:
   if not self.closed:self.root.after(30,self.popup_click_tick)
 def panel_target(self,c,x,y):
  hit=self.close_target
  if hit and hit[0] is c:
   t,r=hit[1:];bx,by=self.close_position(c,t,r)
   if (x-bx)**2+(y-by)**2<=(r+2)**2:return t
  return next((t for t in self.panel_apps.get(c,[]) if (x-t['x'])**2+(y-t['y'])**2<=t['r']**2),None)
 def close_position(self,c,t,r):
  return max(r+2,t['x']-t['r']*.76),max(r+2,t['y']-t['r']*.77)
 def clear_panel_hover(self,c):
  c.delete('app-close-hover')
  if self.close_target and self.close_target[0] is c:self.close_target=None
  if self.hover_since and self.hover_since[0] is c:self.hover_since=None;self.hide_thumbnail()
 def panel_hover(self,e,c):
  target=self.panel_target(c,e.x,e.y)
  if c is not self.c:c.configure(cursor='hand2' if any((e.x-a)**2+(e.y-b)**2<r*r for a,b,r,_,_ in c._controls) else '')
  if target and not target['window']:target['window']=self.existing_window(target['app'])
  if not target or not target['window']:
   if self.thumbnail and self.hover_since:self.root.after(220,lambda:self.thumbnail_leave(c))
   else:self.clear_panel_hover(c)
   return
  if self.hover_since and self.hover_since[:2]==(c,target['window']['id']):return
  self.clear_panel_hover(c);token=(c,target['window']['id'],time.monotonic_ns());self.hover_since=token
  def show():
   if self.closed or self.hover_since!=token or not c.winfo_exists() or not c.winfo_ismapped():return
   px,py=c.winfo_pointerxy();t=self.panel_target(c,px-c.winfo_rootx(),py-c.winfo_rooty())
   if not t or not t['window'] or t['window']['id']!=token[1]:return
   r=max(5,min(8,t['r']*.38));x,y=self.close_position(c,t,r);self.close_target=(c,t,r)
   c.delete('app-close-hover');c.create_oval(x-r,y-r,x+r,y+r,fill='#a441e9',outline='#f4d0ff',width=1,tags='app-close-hover');q=r*.42
   c.create_line(x-q,y-q,x+q,y+q,fill='#fff0f5',width=max(1,int(r*.2)),capstyle='round',tags='app-close-hover');c.create_line(x-q,y+q,x+q,y-q,fill='#fff0f5',width=max(1,int(r*.2)),capstyle='round',tags='app-close-hover')
   self.show_thumbnail(c,t,token)
  self.root.after(190,show)
 def hide_thumbnail(self):
  self.thumbnail_token=None
  if self.thumbnail:
   try:self.thumbnail.destroy()
   except tk.TclError:pass
   self.thumbnail=None
 def thumbnail_leave(self,c):
  if self.closed or not c.winfo_exists():return
  x,y=self.root.winfo_pointerxy();t=self.panel_target(c,x-c.winfo_rootx(),y-c.winfo_rooty())
  if t and t['window'] and self.hover_since and self.hover_since[:2]==(c,t['window']['id']):return
  d=self.thumbnail
  if d and d.winfo_exists() and d.winfo_rootx()<=x<d.winfo_rootx()+d.winfo_width() and d.winfo_rooty()<=y<d.winfo_rooty()+d.winfo_height():return
  self.clear_panel_hover(c)
 def show_thumbnail(self,c,t,token):
  if self.closed or self.hover_since!=token:return
  self.hide_thumbnail();self.thumbnail_token=token;wid=token[1];sw=self.root.winfo_screenwidth();sh=self.root.winfo_screenheight();w=min(290,max(160,int(sw*.26)));h=min(205,max(112,int(sh*.29)));x=max(4,min(sw-w-4,int(c.winfo_rootx()+t['x']-w/2)));y=int(c.winfo_rooty()+c.winfo_height()+7) if c is not self.c else int(c.winfo_rooty()+t['y']-t['r']-h-12);y=max(3,min(sh-h-3,y));d=tk.Toplevel(self.root);self.thumbnail=d;d.withdraw();d.overrideredirect(True);d.title('Anteprima · Orion');d.attributes('-topmost',True);d.geometry(f'{w}x{h}+{x}+{y}');cv=tk.Canvas(d,bg='#14182d',highlightthickness=0,bd=0);cv.pack(fill='both',expand=True)
  skin=self.thumbnail_skin(w,h,int(c.winfo_rootx()+t['x']-x));d._skin=self.pix(skin,(w,h));cv.create_image(0,0,image=d._skin,anchor='nw');cv.create_rectangle(12,15,w-12,h-34,fill='#090f22',outline='#495580');cv.create_text(w/2,h-17,text=t['window']['name'][:max(12,(w-20)//7)],fill=FG,font=('Sans',9,'bold'));d._content=cv;d._dims=(w,h);d._window=t['window'];d._image=None
  cv.bind('<Button-1>',lambda e:(self.clear_panel_hover(c),self.activate_window(t['window'])));d.bind('<Leave>',lambda e:self.root.after(170,lambda:self.thumbnail_leave(c)))
  self.map_shaped(d,w,h,x,y,skin.getchannel('A'))
  d.lift();self.thumbnail_paint(d,self.thumbnail_cache.get(wid),'Caricamento anteprima…');self.thumbnail_refresh(token,self.thumbnail_epoch)
 def thumbnail_skin(self,w,h,anchor):
  z=3;W,H=w*z,h*z;im=Image.new('RGBA',(W,H));im.alpha_composite(neon_surface(w,h-8,True,21,True).resize((W,H-8*z)),(0,8*z));dr=ImageDraw.Draw(im);p=max(14,min(w-14,anchor))*z;dr.polygon(((p,1),(p-10*z,9*z),(p+10*z,9*z)),fill='#433064');dr.line(((p-10*z,9*z),(p,1),(p+10*z,9*z)),fill='#c48aff',width=2*z);return im.resize((w,h),Image.Resampling.LANCZOS)
 def thumbnail_paint(self,d,im,message='Anteprima non disponibile'):
  cv=d._content;w,h=d._dims;cv.delete('preview-content')
  if im is None:cv.create_text(w/2,(h-16)/2,text=message,fill=MUT,font=('Sans',10),width=w-30,tags='preview-content');return
  img=im.copy();img.thumbnail((w-34,h-55),Image.Resampling.LANCZOS);d._image=ImageTk.PhotoImage(img);cv.create_image(w/2,(h-16)/2,image=d._image,tags='preview-content')
 def thumbnail_refresh(self,token,epoch):
  if self.closed or self.thumbnail_token!=token or self.thumbnail_epoch!=epoch or not self.thumbnail:return
  if self.thumbnail_busy or self.capture_pending:self.root.after(250,lambda:self.thumbnail_refresh(token,epoch));return
  self.thumbnail_busy=True;wid=token[1]
  def done(images,err):
   self.thumbnail_busy=False
   if self.closed or self.thumbnail_token!=token or self.thumbnail_epoch!=epoch or not self.thumbnail:return
   im=(images or {}).get(wid)
   if im is not None:
    self.thumbnail_cache[wid]=im
    while len(self.thumbnail_cache)>8:self.thumbnail_cache.pop(next(iter(self.thumbnail_cache)))
   self.thumbnail_paint(self.thumbnail,im or self.thumbnail_cache.get(wid),'Anteprima non ancora disponibile');self.root.after(1000,lambda:self.thumbnail_refresh(token,epoch))
  self.async_call(lambda:capture_many([wid]),done)
 def close_window(self,w):
  # Send EWMH close, never SIGKILL. Applications retain their save prompts.
  if w and re.fullmatch(r'0x[0-9a-fA-F]+',w.get('id','')):
   self.async_call(lambda:run(['wmctrl','-ic',w['id']],3))
 def click_close(self,e,c):
  hit=self.close_target
  if hit and hit[0] is c:
   t,r=hit[1:];x,y=self.close_position(c,t,r)
   if (e.x-x)**2+(e.y-y)**2<=(r+2)**2:
    self.clear_panel_hover(c);self.close_window(t['window']);return True
  return False
 def middle_close(self,e,c):
  target=self.panel_target(c,e.x,e.y)
  if target and target['window']:self.close_window(target['window'])
 def folder_move(self,a,remove=False):
  cfg=app_folders.load();ident=a['id']
  if remove:cfg['moves'][ident]='';app_folders.save(cfg);self.refresh_apps();return
  d,b=self.dialog('Cartelle applicazioni','Scegli una cartella o creane una',width=380,height=420)
  choices={app_folders.ADOBE:'Adobe Photoshop',**cfg['folders']};ids=list(choices);lst=GlassList(b,height=6);lst.pack(fill='x',pady=4)
  for k in ids:lst.insert('end',choices[k])
  if ids:lst.selection_set(0)
  def assign(dest):
   cfg['moves'][ident]=dest;app_folders.save(cfg);d.destroy();self.refresh_apps()
  def selected():
   if lst.curselection():assign(ids[lst.curselection()[0]])
  def create():
   name=entry.get().strip()[:60]
   if not name:return
   import uuid
   key='orion-folder-'+uuid.uuid4().hex;cfg['folders'][key]=name;assign(key)
  self.button(b,'Sposta nella cartella selezionata',selected).pack(fill='x',pady=2)
  entry=ttk.Entry(b);entry.pack(fill='x',pady=5);self.button(b,'Crea nuova cartella',create).pack(fill='x',pady=2)
 def folder_dissolve(self,a):
  cfg=app_folders.load();ident=a['id'];cfg['folders'].pop(ident,None)
  for m in a.get('folder',[]):cfg['moves'][m['id']]=''
  app_folders.save(cfg);self.folder_id=None;self.refresh_apps()
 def app_context(self,e,t):
  a=t['app'];w=t['window'] or self.existing_window(a);ident=a.get('id');by={v['id']:v for v in self.apps+app_folders.flatten(self.apps)};name=a.get('name') or (w['name'] if w else 'Applicazione')
  d,b=self.dialog(name,'Opzioni applicazione',width=320,height=310,position=(e.x_root,e.y_root),header_image=self.icon(a,64));d._from_panel=t['dynamic'];self.apply_visibility()
  def action(label,cb):self.button(b,label,lambda:(d.destroy(),cb())).pack(fill='x',pady=2)
  if 'folder' in a:
   action('Apri cartella',lambda:self.open_app(a))
   action('Separa applicazioni',lambda:self.folder_dissolve(a));return
  if ident:
   action('Disinstalla applicazione…',lambda:self.uninstall_app(a))
  if w:
   action('Attiva finestra',lambda:self.activate_window(w))
   action('Massimizza / ripristina',lambda:self.async_call(lambda:run(['wmctrl','-ir',w['id'],'-b','toggle,maximized_vert,maximized_horz'],3)))
   action('Chiudi finestra',lambda:self.close_window(w))
  elif ident in HORIZON_BY_ID:action('Apri applicazione',lambda:self.launch_horizon(HORIZON_BY_ID[ident]))
  elif ident in by:action('Apri applicazione',lambda:self.open_app(by[ident]))
  elif ident=='orion-settings.desktop':action('Apri Impostazioni',self.settings)
  elif ident=='orion-shell.desktop':action('Apri Shell',lambda:self.quick('terminal'))
  elif ident in TERMINAL_IDS:action('Apri terminale',lambda:self.open_app(a))
  if ident in by or ident in prefs.get('pins',[]):
   def pin():
    pins=list(prefs.get('pins',[]))
    if ident in pins:pins.remove(ident)
    elif len(pins)>=5:self.error('Il pannello supporta cinque applicazioni fissate. Rimuovine una prima.');return
    else:pins.append(ident)
    prefs['pins']=pins;save();self.dynamic_signature=None;self.draw_panels()
   action('Rimuovi dal pannello' if ident in prefs.get('pins',[]) else 'Fissa al pannello',pin)
  if ident in by and by[ident].get('file'):
   action('Aggiungi al desktop',lambda:self.add_desktop_app(by[ident]))
  if ident in by and by[ident].get('file'):
   action('Sposta in cartella…',lambda:self.folder_move(a))
   if self.folder_id:action('Rimuovi dalla cartella',lambda:self.folder_move(a,True))
 def windows_uninstall(self,target):
  # Close Bloom before handing focus to the actual installer; refresh after it exits.
  self.set_open(False)
  try:proc=subprocess.Popen(['/usr/bin/orion-installer','--remove-win',target],start_new_session=True)
  except OSError as e:self.error('Impossibile aprire Orion Installer: '+str(e));return
  def poll():
   if self.closed:return
   if proc.poll() is None:self.root.after(500,poll)
   else:self.refresh_apps()
  self.root.after(500,poll)
 def uninstall_app(self,a):
  ident=a.get('id','')
  if re.fullmatch(r'orion-webapp-[a-z0-9][a-z0-9-]{0,62}\.desktop',ident):
   if not launch(['/usr/bin/orion-installer','--remove',ident.removesuffix('.desktop')]):self.error('Impossibile aprire Orion Installer.')
   return
  if re.fullmatch(r'orion-win-[a-f0-9]{24}\.desktop',ident):
   self.windows_uninstall(ident.removesuffix('.desktop'));return
  pkg=desktop_package(a.get('id',''))
  if pkg:
   if not launch(['/usr/bin/orion-installer','--remove-apk',pkg]):self.error('Impossibile aprire Orion Installer.')
   return
  from windows_remove import is_windows
  if is_windows(a.get('file','')):
   self.windows_uninstall(a['file']);return
  from package_remove import package_for_desktop
  def done(pkg,err):
   if err or not pkg:self.error('Applicazione non gestita da Orion Installer, oppure componente di sistema protetto.');return
   if not launch(['/usr/bin/orion-installer','--remove',pkg]):self.error('Impossibile aprire Orion Installer.')
  self.async_call(lambda:package_for_desktop(a),done)
 def desktop_tick(self):
  if self.closed:return
  if not self.desktop_scan_pending:
   self.desktop_scan_pending=True
   def done(entries,err):
    self.desktop_scan_pending=False
    if not err and entries is not None and entries!=self.desktop_entries:
     self.desktop_entries=entries;self.desktop_art.clear()
     if not self.desktop_drag:self.draw_desktop()
   self.async_call(lambda:scan_directory(self.desktop_dir),done)
  self.root.after(1600,self.desktop_tick)
 def desktop_image(self,name,is_dir,size):
  ext=Path(name).suffix.lower().lstrip('.')
  path=A/('type-'+('folder' if is_dir else ext)+'.png')
  if not path.is_file():path=A/'type-generic.png'
  if ext=='desktop' and not is_dir:
   app=next((a for a in app_folders.flatten(self.apps) if a.get('id')==name),None)
   if app:return self.fitted(self.icon(app,size),size)
   try:
    cfg=configparser.ConfigParser(interpolation=None);cfg.read(self.desktop_dir/name,encoding='utf-8');entry=cfg['Desktop Entry'];return self.fitted(self.icon({'id':name,'name':entry.get('Name',name),'icon':entry.get('Icon','')},size),size)
   except (OSError,ValueError,KeyError,configparser.Error):pass
  if path.is_file():return self.fitted(Image.open(path),size)
  return self.fitted(self.icon({'name':name,'icon':'folder' if is_dir else 'text-x-generic'},size),size)
 def paint_desktop_files(self,bg):
  self.desktop_cells=[r for r in grid_slots(self.w,self.h,self.scale) if not self.activation_reserve or not activation.intersects(r,self.activation_reserve)];self.desktop_icons=[]
  cells=self.desktop_cells;capacity=len(cells)
  if not capacity:return
  saved=prefs.get('desktop_positions',{});saved=saved if isinstance(saved,dict) else {}
  positions=arrange(self.desktop_entries,saved);self.desktop_slots=positions
  self.desktop_pages=max(1,1+max(positions.values(),default=0)//capacity);self.desktop_page=min(self.desktop_page,self.desktop_pages-1)
  for name,is_dir,link in self.desktop_entries:
   slot=positions[name];page,index=divmod(slot,capacity)
   if page!=self.desktop_page:continue
   x,y,x2,y2=cells[index];cw=x2-x;ch=y2-y;size=max(30,min(round(57*self.scale),cw-18,ch-32));fs=max(10,min(16,round(13*self.scale)))
   selected=name==self.desktop_selected;key=(name,is_dir,link,cw,ch,size,fs,selected)
   art=self.desktop_art.get(key)
   if art is None:
    art=Image.new('RGBA',(cw,ch));d=ImageDraw.Draw(art)
    if selected:d.rounded_rectangle((2,2,cw-3,ch-3),radius=10,fill=(32,64,108,184),outline='#7cb5f2',width=1)
    icon=self.desktop_image(name,is_dir,size);art.alpha_composite(icon,((cw-size)//2,4));d=ImageDraw.Draw(art)
    if link:
     d.rounded_rectangle((cw//2+size//2-13,size-7,cw//2+size//2+1,size+7),radius=4,fill='#18345e',outline='#a0dfff');d.text((cw//2+size//2-6,size),'↗',fill='white',anchor='mm')
    try:font=ImageFont.truetype('DejaVuSans.ttf',fs)
    except OSError:font=ImageFont.load_default()
    name_label=next((a['name'] for a in app_folders.flatten(self.apps) if a.get('id')==name),name.removesuffix('.desktop')) if not is_dir else name
    # Wrap at character boundaries, never extend the label beyond its cell.
    lines=[];rest=name_label.replace('\n',' ').replace('\r',' ');limit=cw-10
    suffix=Path(rest).suffix if not is_dir else ''
    if suffix and d.textlength(rest,font=font)>limit and d.textlength(suffix,font=font)<=limit:
     stem=rest[:-len(suffix)];short=stem
     while short and d.textlength(short+('…' if short!=stem else ''),font=font)>limit:short=short[:-1]
     lines=[short+('…' if short!=stem else ''),suffix];rest=''
    else:
     for _ in range(2):
      n=len(rest)
      while n>1 and d.textlength(rest[:n],font=font)>limit:n-=1
      if n<len(rest) and ' ' in rest[:n] and rest[:n].rfind(' ')>n//2:n=rest[:n].rfind(' ')+1
      line=rest[:n].strip();rest=rest[n:].lstrip();lines.append(line)
      if not rest:break
     if rest:
      while lines[-1] and d.textlength(lines[-1]+'…',font=font)>limit:lines[-1]=lines[-1][:-1]
      lines[-1]+='…'
    for i,line in enumerate(lines):d.text((cw//2,size+10+i*(fs+3)),line,font=font,anchor='mt',fill='#e8f4ff',stroke_width=1,stroke_fill='#061025')
    if len(self.desktop_art)>350:self.desktop_art.clear()
    self.desktop_art[key]=art
   bg.alpha_composite(art,(x,y));self.desktop_icons.append((name,(x,y,x2,y2),is_dir,slot))
 def desktop_at(self,x,y):
  return next((v for v in self.desktop_icons if v[1][0]<=x<v[1][2] and v[1][1]<=y<v[1][3]),None)
 def desktop_press(self,item,e):
  name=item[0];self.desktop_selected=name;self.desktop_drag=(name,e.x,e.y);self.draw_desktop()
 def drag_desktop(self,e):
  if self.open or not self.desktop_drag:return
  name,x,y=self.desktop_drag
  if abs(e.x-x)+abs(e.y-y)<7:return
  self.c.delete('desktop-drag');self.c.create_rectangle(e.x-38,e.y-25,e.x+38,e.y+25,fill='#173357',outline=CYAN,stipple='gray50',tags='desktop-drag');self.c.create_text(e.x,e.y,text=name[:24],fill=FG,width=72,tags='desktop-drag')
 def drop_desktop(self,e):
  if not self.desktop_drag:return
  name,x,y=self.desktop_drag;self.desktop_drag=None;self.c.delete('desktop-drag')
  if abs(e.x-x)+abs(e.y-y)>=7:
   index=next((i for i,(a,b,c,d) in enumerate(self.desktop_cells) if a<=e.x<c and b<=e.y<d),None)
   if index is not None:
    prefs['desktop_positions']=move_slot(self.desktop_slots,name,self.desktop_page*len(self.desktop_cells)+index);save()
   self.desktop_last_click=None;self.draw_desktop();return
  now=time.monotonic();last=self.desktop_last_click
  if last and last[0]==name and now-last[1]<.5:
   self.desktop_last_click=None;self.open_desktop_path(self.desktop_dir/name)
  else:self.desktop_last_click=(name,now)
 def open_desktop_path(self,path):
  path=Path(path)
  if path.is_dir():first(['orion-files',str(path)],['xdg-open',str(path)]);return
  if path.suffix.lower() in ('.deb','.oex','.apk','.exe','.msi') and executable('/usr/bin/orion-installer'):launch(['/usr/bin/orion-installer',str(path)]);return
  if path.suffix.lower()=='.desktop':
   trusted=next((a for a in app_folders.flatten(self.apps) if a.get('id')==path.name and a.get('file')),None)
   if trusted and os.access(path,os.X_OK):
    try:
     if path.read_bytes()==Path(trusted['file']).read_bytes():self.open_app(trusted);return
    except OSError:pass
   if not os.access(path,os.X_OK):self.error('Collegamento non autorizzato: abilita il permesso di esecuzione solo se ne conosci la provenienza.');return
   self.root._modal_child=True
   try:ok=messagebox.askyesno('Collegamento desktop','Avviare '+path.name+'? Esegui solo collegamenti affidabili.',parent=self.root)
   finally:self.root._modal_child=False
   if ok:launch(['gio','launch',str(path)])
   return
  first(['xdg-open',str(path)],['gio','open',str(path)])
 def desktop_refresh(self):
  self.desktop_entries=scan_directory(self.desktop_dir);self.desktop_art.clear();self.draw_desktop()
 def desktop_context(self,e):
  d,b=self.dialog('Icone desktop','Organizza gli elementi della cartella Desktop',width=330,height=350,position=(e.x_root,e.y_root))
  def action(name,cb):self.button(b,name,lambda:(d.destroy(),cb())).pack(fill='x',pady=2)
  def sort():
   prefs['desktop_positions']={};save();self.desktop_page=0;self.desktop_selected=None;self.desktop_refresh()
  def page(delta):self.desktop_page=max(0,min(self.desktop_pages-1,self.desktop_page+delta));self.draw_desktop()
  action('Ordina per nome / allinea',sort);action('Nuova cartella',lambda:self.desktop_name_dialog(None));action('Aggiorna elementi',self.desktop_refresh)
  if getattr(self,'desktop_pages',1)>1:
   self.status(b,f'Pagina {self.desktop_page+1} di {self.desktop_pages}')
   action('Pagina precedente',lambda:page(-1));action('Pagina successiva',lambda:page(1))
  action('Apri cartella Desktop',lambda:self.open_desktop_path(self.desktop_dir))
 def desktop_name_dialog(self,old):
  d,b=self.dialog('Rinomina' if old else 'Nuova cartella','Nome elemento',width=350,height=230);v=tk.StringVar(master=d,value=old or '');entry=ttk.Entry(b,textvariable=v);entry.pack(fill='x',pady=5);entry.focus_force();entry.selection_range(0,'end');status=self.status(b)
  def submit(e=None):
   name=v.get()
   if not name or name in ('.','..') or '/' in name or '\x00' in name or name.startswith('.'):status.configure(text='Inserisci un nome valido e visibile.');return
   try:
    self.desktop_dir.mkdir(parents=True,exist_ok=True);target=self.desktop_dir/name
    if old==name:d.destroy();return
    if target.exists() or target.is_symlink():raise FileExistsError('Esiste già un elemento con questo nome.')
    if old:
     (self.desktop_dir/old).rename(target);positions=dict(self.desktop_slots);positions[name]=positions.pop(old);prefs['desktop_positions']=positions;save()
    else:target.mkdir()
   except (OSError,ValueError,KeyError) as err:status.configure(text=str(err));return
   d.destroy();self.desktop_selected=name;self.desktop_refresh()
  entry.bind('<Return>',submit);self.button(b,'Salva' if old else 'Crea',submit).pack(fill='x',pady=5)
 def file_context(self,e,item):
  name,_,is_dir,_=item;path=self.desktop_dir/name;self.desktop_selected=name;self.draw_desktop();d,b=self.dialog(name,'Cartella' if is_dir else 'File desktop',width=340,height=330,position=(e.x_root,e.y_root),header_image=self.desktop_image(name,is_dir,64))
  def action(label,cb):self.button(b,label,lambda:(d.destroy(),cb())).pack(fill='x',pady=2)
  action('Apri',lambda:self.open_desktop_path(path));action('Rinomina',lambda:self.desktop_name_dialog(name));action('Apri posizione in Orion Files',lambda:first(['orion-files',str(self.desktop_dir)],['xdg-open',str(self.desktop_dir)]))
  if not is_dir and path.suffix.lower() in ('.oex','.deb','.apk','.exe','.msi'):action('Installa pacchetto',lambda:first(['orion-installer',str(path)]))
  if not is_dir and path.suffix.lower() in ('.txt','.py','.js','.json','.xml','.html','.css','.md','.sh','.conf','.ini','.smali'):action('Modifica con editor',lambda:first(['mousepad',str(path)]))
  if shutil.which('orion-shield'):action('Analizza con Orion Shield',lambda:first(['orion-shield','--scan',str(path)]))
  if shutil.which('orion-archive'):
   action('Comprimi in archivio…',lambda:first(['orion-archive','compress','--',str(path)]))
   if path.is_file() and path.name.lower().endswith(('.zip','.rar','.ocr','.7z','.tar','.tgz','.gz','.bz2','.xz','.zst','.iso','.cab','.cpio','.deb','.oex','.rpm','.apk','.jar','.lha','.xar')):action('Estrai archivio…',lambda:first(['orion-archive','extract','--',str(path)]))
  action('Copia percorso',lambda:(self.root.clipboard_clear(),self.root.clipboard_append(str(path))))
  def properties():
   try:
    st=path.lstat();info=f'{path}\n{st.st_size:,} byte · permessi {st.st_mode & 0o777:o}\nModificato: {time.strftime("%d/%m/%Y %H:%M",time.localtime(st.st_mtime))}'
    d2,b2=self.dialog('Proprietà',name,width=380,height=260);self.status(b2,info)
   except OSError as err:self.error(str(err))
  action('Proprietà',properties)
  def trash():
   if not messagebox.askyesno('Cestino','Spostare '+name+' nel cestino?',parent=self.root):return
   def done(result,err):
    if err or not result or result[0]:self.error('Impossibile spostare nel cestino: '+(str(err) if err else result[2] if result else ''))
    else:self.desktop_selected=None;self.desktop_refresh()
   self.async_call(lambda:run(['gio','trash',str(path)],10),done)
  action('Sposta nel cestino',trash)
  if getattr(self,'desktop_pages',1)>1:
   def move_page():
    cap=len(self.desktop_cells);target=((self.desktop_page+1)%self.desktop_pages)*cap;used=set(self.desktop_slots.values());free=next((i for i in range(target,target+cap) if i not in used),None)
    if free is None:self.error('La pagina successiva è piena.');return
    prefs['desktop_positions']=move_slot(self.desktop_slots,name,free);save();self.desktop_page=free//cap;self.draw_desktop()
   action('Sposta nella pagina successiva',move_page)
 def async_call(self,func,done=None):
  f=self.pool.submit(func)
  def cb(f):
   try:self.events.put((done,f.result(),None))
   except Exception as e:self.events.put((done,None,e))
  f.add_done_callback(cb)
 def tick(self):
  if self.closed:return
  redraw=False
  while not self.events.empty():
   cb,r,e=self.events.get_nowait()
   if cb:
    try:cb(r,e)
    except tk.TclError:pass
    except Exception as err:
     print('Orion callback:',repr(err),file=sys.stderr)
  while not self.notifq.empty():
   self.notifications.insert(0,self.notifq.get_nowait());self.notifications=self.notifications[:100];redraw=True
  if time.monotonic()>=getattr(self,"next_season_check",0):
   self.next_season_check=time.monotonic()+15
   if getattr(self,"seasonal_signature",None)!=(seasonal_tracker(),bool(shutil.which("orion-play")),bool(shutil.which("orion-santa")),bool(shutil.which("orionplay-ps"))):redraw=True
  if redraw:self.draw_panels()
  self.root.after(100,self.tick)
 def window_tick(self):
  if self.closed:return
  if not self.window_pending:
   self.window_pending=True
   def collect():
    windows=scan_ewmh_windows()
    if windows is not None:native_icons.enrich(windows,app_folders.flatten(self.apps),branded_icon,lambda a: next((Path(p) for n in icon_names(a) if n not in native_icons.GENERIC for p in theme_icon_paths(n,self.system_icon_theme,icon_roots())),None))
    return windows
   def done(r,e):
    self.window_pending=False
    if not e and r is not None:
     changed=self.windows!=r;self.windows=r;self.thumbnail_cache={k:v for k,v in self.thumbnail_cache.items() if any(w['id']==k for w in r)}
     if not r:self.app_foreground=False;self.apply_visibility()
     self.resolve_pending()
     if changed:self.draw_panels()
     if not self.thumbnail and not self.capture_pending and not self.thumbnail_busy and r and time.monotonic()-self.last_capture>2.5:
      self.capture_pending=True;self.last_capture=time.monotonic();ids=[w['id'] for w in r[:5]]
      def captured(images,err):
       self.capture_pending=False
       if not err and images:self.thumbnail_cache.update({k:v for k,v in images.items() if any(w['id']==k for w in self.windows)})
      self.async_call(lambda:capture_many(ids),captured)
    else:self.resolve_pending()
   self.async_call(collect,done)
  self.root.after(550,self.window_tick)
 def media_tick(self):
  if self.closed:return
  if not self.media_pending:
   self.media_pending=True
   def collect():
    candidates=local_players()
    names=run(['playerctl','-l'],2)[1].splitlines()
    for name in names[:8]:
     if not name or name.startswith('-'):continue
     rc,raw,_=run(['playerctl','-p',name,'metadata','--format','{{status}}\t{{title}}\t{{artist}}'],2)
     parts=raw.split('\t',2)
     if rc==0 and len(parts)>=2 and parts[0] in ('Playing','Paused') and parts[1]:
      candidates.append({'kind':'mpris','id':name,'name':name,'status':parts[0],'title':parts[1],'artist':parts[2] if len(parts)>2 else '', 'actions':['previous','play-pause','next']})
    # Prefer real playing source; keep same source when multiple are playing.
    current=self.media_state.get('id');candidates.sort(key=lambda v:(v.get('status')!='Playing',v.get('id')!=current,v.get('kind')!='local'))
    if candidates:return candidates[0]
    # Legacy MPRIS players may expose status without metadata.
    rc,raw,_=run(['playerctl','-a','status'],2)
    if rc==0 and 'Playing' in raw.splitlines():return {'kind':'mpris','id':'','name':'Multimedia','title':'Riproduzione in corso','status':'Playing','artist':'','actions':['previous','play-pause','next']}
    return {}
   def done(r,e):
    self.media_pending=False
    if e:return
    state={k:v for k,v in (r or {}).items() if k!='updated'}
    old=self.media_state;self.media_state=state;self.playing=state.get('status')=='Playing'
    if (old.get('status')=='Playing')!=self.playing:self.draw_panels()
   self.async_call(collect,done)
  self.root.after(1000,self.media_tick)
 def refresh(self):
  if self.closed:return
  if not self.refresh_pending:
   self.refresh_pending=True;scan=time.monotonic()-self.last_app_scan>=4
   if scan:self.last_app_scan=time.monotonic()
   def collect():
    target=prefs.get('ping_target') or ''
    if not target:
     r=run(['ip','route','show','default'])[1];m=re.search(r'\bvia\s+(\S+)',r);target=m.group(1) if m else ''
    ping='—'
    if target and re.fullmatch(r'[A-Za-z0-9:.%_-]+',target) and not target.startswith('-'):
     res=run(['env','LC_ALL=C','ping','-n','-c','1','-W','1',target],3);m=re.search(r'time[=<]([\d.]+)',res[1]);ping=f'{float(m.group(1)):.0f} ms' if m else '—'
    return ping,apps_scan() if scan else None,selected_theme() if scan else None
   def done(r,e):
    self.refresh_pending=False
    if e or not r:return
    ping,apps,theme=r
    try:self.ping_history.append(float(ping.split()[0]));self.ping_history=self.ping_history[-40:]
    except (ValueError,IndexError):pass
    changed=ping!=self.ping;self.ping=ping
    if apps is not None and (apps!=self.apps or theme!=self.system_icon_theme):
     self.apps=apps;self.system_icon_theme=theme;theme_index.cache_clear();self.iconcache.clear();self.dynamic_signature=None;self.page=min(self.page,max(0,math.ceil(len(self.bloom_apps())/8)-1));self.draw_desktop()
     if self.overlay and self.overlay.winfo_exists():self.draw_overlay()
    elif changed:self.draw_panels()
   self.async_call(collect,done)
  self.root.after(3500,self.refresh)
 def decorate_popup(self,d):
  # Motif expects a property whose type is the Motif atom, not CARDINAL.
  # Set it on Tk's real WM client (the wrapper), never on the root or WM frame.
  if not d.winfo_exists():return
  import ctypes as C,ctypes.util
  X=C.CDLL(ctypes.util.find_library('X11'));X.XOpenDisplay.argtypes=[C.c_char_p];X.XOpenDisplay.restype=C.c_void_p;display=X.XOpenDisplay(None)
  if not display:return
  X.XQueryTree.argtypes=[C.c_void_p,C.c_ulong,C.POINTER(C.c_ulong),C.POINTER(C.c_ulong),C.POINTER(C.POINTER(C.c_ulong)),C.POINTER(C.c_uint)];X.XFree.argtypes=[C.c_void_p];X.XCloseDisplay.argtypes=[C.c_void_p];X.XInternAtom.argtypes=[C.c_void_p,C.c_char_p,C.c_int];X.XInternAtom.restype=C.c_ulong;X.XChangeProperty.argtypes=[C.c_void_p,C.c_ulong,C.c_ulong,C.c_ulong,C.c_int,C.c_int,C.POINTER(C.c_ubyte),C.c_int];X.XSync.argtypes=[C.c_void_p,C.c_int]
  try:
   root=C.c_ulong();parent=C.c_ulong();children=C.POINTER(C.c_ulong)();n=C.c_uint();client=d.winfo_id()
   if X.XQueryTree(display,client,C.byref(root),C.byref(parent),C.byref(children),C.byref(n)):
    if children:X.XFree(children)
    wid=parent.value if parent.value and parent.value!=root.value else client;atom=X.XInternAtom(display,b'_MOTIF_WM_HINTS',0);data=(C.c_ulong*5)(2,0,0,0,0);X.XChangeProperty(display,wid,atom,atom,32,0,C.cast(data,C.POINTER(C.c_ubyte)),5);X.XSync(display,0)
  finally:X.XCloseDisplay(display)
 def dialog(self,title,subtitle='',width=420,height=490,position=None,header_image=None):
  if self.hover_since:self.clear_panel_hover(self.hover_since[0])
  if self.pop and self.pop.winfo_exists():self.pop.destroy()
  d=tk.Toplevel(self.root);self.pop=d;d.withdraw();d.title(title+' · Orion');d.configure(bg=BG);d.overrideredirect(True)
  sw=self.root.winfo_screenwidth();sh=self.root.winfo_screenheight();margin=12
  # The top bubbles have fixed semantic anchors. Use the actual scaled geometry,
  # not the mouse location or a hard-coded 65 px y coordinate.
  s=self.scale*float(prefs['bubble_scale']);rx=self.root.winfo_rootx();ry=self.root.winfo_rooty()
  anchors={'Notifiche':(rx+77.5*s,ry+79*s),'Rete e latenza':(rx+self.w-153.5*s,ry+79*s),'Wi-Fi':(rx+self.w-153.5*s,ry+79*s),'Audio':(rx+self.w-230.5*s,ry+79*s),'Bluetooth':(rx+self.w-76.5*s,ry+79*s)}
  anchor=self.popup_anchor;self.popup_anchor=None
  top=anchors.get(title)
  if title in ('Rete e latenza','Wi-Fi') and anchor and anchor[0]<rx+self.w/2:top=(rx+203*s,ry+79*s)
  from_panel=title in ('Finestre e desktop','Impostazioni Orion','Multimedia','Data e ora','Meteo') and anchor is not None
  if from_panel:top=(anchor[0],ry+74*s)
  width=max(120,min(int(width),sw-2*margin));height=int(height)
  if top:
   x=round(top[0]-width/2);y=round(top[1]+13);height=min(height,sh-y-margin)
  elif position:
   x,y=position;height=min(height,sh-2*margin)
  else:
   height=min(height,sh-2*margin);x=(sw-width)//2;y=(sh-height)//2
  context_menu=bool(position and ((self.popup_trigger and self.popup_trigger[0]=='right') or title=='Icone desktop'))
  if context_menu:
   mx,my=position;tail_left=mx+16+width<=sw-margin;x=mx+10 if tail_left else mx-width-10;y=my-26
  x=max(margin,min(int(x),sw-width-margin));height=max(100,min(height,sh-2*margin));y=max(margin,min(int(y),sh-height-margin))
  d._opened_at=time.monotonic();d._ready=False;d._trigger=self.popup_trigger;d._from_panel=from_panel;d._desktop_popup=not self.app_foreground;d._popup_rect=(x,y,width,height);d.geometry(f'{width}x{height}+{x}+{y}');d.bind('<Escape>',lambda e:d.destroy());d.protocol('WM_DELETE_WINDOW',d.destroy)
  # Render the outer rounded shape and border using the exact same alpha mask.
  # Interior widgets are inset beyond the radius, so no corners or controls get clipped.
  def popup_skin(hh,yy):
   if not context_menu:return neon_surface(width,hh,False,23,True)
   offset=10 if tail_left else 0;img=Image.new('RGBA',(width,hh));img.alpha_composite(neon_surface(width-10,hh,False,23,True),(offset,0));dr=ImageDraw.Draw(img);edge=10 if tail_left else width-11;tip=0 if tail_left else width-1;ay=max(24,min(hh-24,int(my-yy)));dr.polygon([(edge,ay-9),(tip,ay),(edge,ay+9)],fill=BG);dr.line([(edge,ay-9),(tip,ay),(edge,ay+9)],fill='#9970d2',width=2);return img
  skin=popup_skin(height,y)
  d._alpha=skin.getchannel('A');d._skin=ImageTk.PhotoImage(skin);back=tk.Label(d,image=d._skin,bg=BG,bd=0,highlightthickness=0);back.place(x=0,y=0,relwidth=1,relheight=1)
  compact=sh<650;inset=10 if compact else 14;left_inset=inset+(10 if context_menu and tail_left else 0);shell=tk.Frame(d,bg=BG);shell.place(x=left_inset,y=inset,relwidth=1,width=-2*inset-(10 if context_menu else 0),relheight=1,height=-2*inset)
  head=tk.Canvas(shell,bg=BG,highlightthickness=0,bd=0,height=54 if compact else 70);head.pack(fill='x',pady=(0,4))
  hdrasset={'Wi-Fi':'wifi','Alimentazione':'power','Multimedia':'media','Audio':'audio','Bluetooth':'bluetooth','Rete e latenza':'wifi','Notifiche':'bell','Finestre e desktop':'windows'}.get(title,'orb');hi=ImageTk.PhotoImage(self.fitted(header_image if header_image is not None else Image.open(A/(hdrasset+'.png')),34));head._icon=hi;head._subtitle=subtitle;head._toggle=None
  def draw_head(e=None):
   hw=max(80,head.winfo_width());hh=54 if compact else 70;head.delete('all');head._photo=ImageTk.PhotoImage(popup_skin(d._popup_rect[3],d._popup_rect[1]).crop((left_inset,inset,left_inset+hw,inset+hh)));head.create_image(0,0,image=head._photo,anchor='nw');tile=40 if compact else 52;head._tile=glass_surface(tile,tile,True,12);head.create_image(4,(hh-tile)//2,image=head._tile,anchor='nw');head.create_image(4+tile//2,hh//2,image=hi);limit=hw-tile-20-(64 if head._toggle else 0);titlefont=tkfont.Font(family='Sans',size=14 if compact else 16,weight='bold');shown=title;
   while shown and titlefont.measure(shown+('…' if shown!=title else ''))>max(65,limit):shown=shown[:-1]
   head.create_text(tile+15,4 if compact else 8,text=shown+('…' if shown!=title else ''),fill=FG,anchor='nw',font=titlefont);head._font=titlefont;head.create_text(tile+15,28 if compact else 36,text=head._subtitle,fill=MUT,anchor='nw',font=('Sans',8 if compact else 9),width=max(65,limit))
   if head._toggle:
    val,callback=head._toggle;x=hw-57;y=(hh-27)//2;head.create_oval(x,y,x+29,y+27,fill='#9a42ea' if val else '#373150',outline='#b782e5');head.create_oval(x+21,y,x+50,y+27,fill='#9a42ea' if val else '#373150',outline='#b782e5');head.create_rectangle(x+13,y+1,x+37,y+26,fill='#9a42ea' if val else '#373150',outline='');cx=x+35 if val else x+14;head.create_oval(cx-10,y+3,cx+10,y+23,fill='#fff5ff',outline='')
  head.bind('<Configure>',draw_head)
  def set_header(text):head._subtitle=text;draw_head()
  def set_switch(value,cb):head._toggle=(value,cb);draw_head()
  def header_click(e):
   if head._toggle and e.x>=head.winfo_width()-64:head._toggle[1]()
  head.bind('<Button-1>',header_click);d._header_text=set_header;d._header_switch=set_switch
  tk.Frame(shell,bg='#45356e',height=1).pack(fill='x',pady=(0,8))
  # No scrollable shell: individual cards sit directly on one continuous glass base.
  body=tk.Frame(shell,bg=BG);body.pack(fill='x',expand=False,anchor='n');pending=[None];last=[(x,y,width,height)]
  def region(e=None):
   if pending[0] is None and d.winfo_exists():pending[0]=d.after(45,fit_popup)
  def fit_popup():
   pending[0]=None
   if not d.winfo_exists():return
   available=sh-2*margin
   if top and sh-y-margin>=260:available=sh-y-margin
   # Let lists allocate space only after the fixed controls have their full height.
   lists=[v for v in body.winfo_children() if isinstance(v,GlassList) and v.winfo_manager()]
   fixed=body.winfo_reqheight()-sum(int(v.cget('height')) for v in lists)+head.winfo_reqheight()+2*inset+18
   for v in lists:
    budget=max(55,(available-fixed)//max(1,len(lists)))
    v.set_budget(budget)
   wanted=max(110,min(available,body.winfo_reqheight()+head.winfo_reqheight()+2*inset+18))
   # Prefer the bubble anchor, but move the popup upward when necessary to fit.
   nx=x;ny=max(margin,min(y,sh-margin-wanted));rect=(nx,ny,width,wanted)
   if rect!=last[0]:
    last[0]=rect;d._popup_rect=rect;newskin=popup_skin(wanted,ny);d._skin=ImageTk.PhotoImage(newskin);d._alpha=newskin.getchannel('A');back.configure(image=d._skin)
    if d._ready:
     d.geometry(f'{width}x{wanted}+{nx}+{ny}');d.update_idletasks();self.shape_window(d,width,wanted,d._alpha)
    else:d.geometry(f'{width}x{wanted}+{nx}+{ny}')
    draw_head()
   # Match the underlying glass color and use the exact skin in empty Canvas
   # areas rather than giving every row a second opaque frame.
   for v in [head,*body.winfo_children()]:
    if isinstance(v,(GlassList,GlassButton,GlassSlider,GlassText,GlassCheck)) and v.winfo_ismapped():v.configure(bg=BG)
  body.bind('<Configure>',region);d.bind('<Configure>',region,add='+');d._fit_popup=region
  def show_once():
   if not d.winfo_exists() or self.pop is not d:return
   # Map only once, after callers have packed the controls. Initial fit and
   # shape are done before the popup reaches the visible screen.
   d.update_idletasks();fit_popup();d.update_idletasks();xx,yy,ww,hh=d._popup_rect
   d.attributes('-topmost',True);self.map_shaped(d,ww,hh,xx,yy,d._alpha);d._ready=True;d.lift();d.focus_force();d._opened_at=time.monotonic();region()
  d.after_idle(show_once)
  # Raw pointer events are the primary dismissal source. Focus changes caused
  # by Tk widgets, reshaping or the WM are not outside clicks.
  if not self.click_monitor or not self.click_monitor.d:
   def outside():
    if not d.winfo_exists() or not d._ready or getattr(d,'_modal_child',False) or getattr(d,'_keep_open',False):return
    focus=self.root.focus_get()
    if focus is not None and (focus.winfo_toplevel()==d or str(focus).startswith(str(d)+'.')):return
    d.destroy()
   d.bind('<FocusOut>',lambda e:d.after(220,outside),add='+')
  return d,body
 def label(self,b,t):return GlassText(b,t)
 def button(self,b,t,cb,small=False):
  return GlassButton(b,t,cb,small)
 def status(self,b,t=''):l=self.label(b,t);l.pack(fill='x',pady=7);return l
 def cmd(self,cmd,label=None):
  def done(r,e):
   if e:msg=str(e)
   else:msg=(r[1] or r[2] or 'Operazione completata') if r[0]==0 else 'Operazione non riuscita · '+(r[2] or r[1] or str(r[0]))
   if label:
    if label.winfo_exists():label.configure(text=msg[:3000])
   elif e or (r and r[0]):self.error(msg)
  self.async_call(lambda:run(cmd,25),done)
 def error(self,s):
  parent=self.pop if self.pop and self.pop.winfo_exists() else self.root;parent._modal_child=True
  try:messagebox.showerror('Orion Desktop',s,parent=parent)
  finally:parent._modal_child=False
 def media(self,act):
  state=self.media_state.copy()
  if state and act not in state.get('actions',[]):return
  def action():
   if state.get('kind')=='local':return (0,'','') if media_request(state['id'],act).get('ok') else (1,'','Lettore non disponibile')
   return run(['playerctl']+(['-p',state['id']] if state.get('id') else [])+[act],3)
  def done(r,e):
   if e or (r and r[0]):
    self.notifications.insert(0,('Multimedia','Controllo non disponibile per la sorgente corrente.',time.time()));self.notifications=self.notifications[:100];self.draw_panels()
  self.async_call(action,done)
 def media_popup(self):
  d,b=self.dialog('Multimedia','',width=380,height=260);info=self.status(b);row=tk.Frame(b,bg=BG);row.pack(fill='x',pady=6)
  for caption,act in [('‹‹','previous'),('Play / pausa','play-pause'),('››','next')]:self.button(row,caption,lambda a=act:self.media(a)).pack(side='left',expand=True,fill='x',padx=2)
  def tick():
   if not d.winfo_exists():return
   v=self.media_state;info.configure(text=(v.get('title','')+'\n'+(v.get('artist') or v.get('name',''))+'\n'+('In riproduzione' if self.playing else 'In pausa')) if v else 'Nessun contenuto multimediale attivo.');d.after(500,tick)
  tick()
 def power_menu(self):
  s=self.scale*float(prefs['bubble_scale']);width=280;height=230;x=self.root.winfo_rootx()+(self.w-width)/2;y=self.root.winfo_rooty()+self.h-101*s-height-12
  d,b=self.dialog('Alimentazione','',width=width,height=height,position=(x,y))
  def action(cmd,label):
   # Close the always-on-top flyout before mapping the independent modal.
   d.destroy();self.pop=None;self.close_overlay();self.hide_thumbnail()
   titles={'suspend':'Sospendi','reboot':'Riavvia','poweroff':'Spegni'}
   verb=titles[cmd]
   if messagebox.askyesno(verb+' il computer?', 'Salva i lavori aperti prima di continuare. '+('Il computer entrerà in sospensione.' if cmd=='suspend' else 'Le applicazioni aperte verranno chiuse.'),parent=self.root,confirm=verb,kind='power'):
    self.cmd(['systemctl',cmd])
  for label,cmd in [('Sospensione','suspend'),('Riavvia','reboot'),('Spegni','poweroff')]:self.button(b,label,lambda c=cmd,l=label:action(c,l)).pack(fill='x',pady=2)
 def show_notifications(self):
  d,b=self.dialog('Notifiche','Cronologia della sessione · '+('Focus attivo' if self.focus else 'Notifiche attive'));box=GlassList(b,height=10);box.pack(fill='both',expand=True)
  for a,t,stamp in self.notifications:box.insert('end',f'{time.strftime("%H:%M",time.localtime(stamp))}  {a} — {t}')
  if not self.notifications:box.insert('end','Nessuna notifica ricevuta')
  def read_notice(e=None):
   sel=box.curselection()
   if sel and sel[0]<len(self.notifications):
    a,t,stamp=self.notifications[sel[0]];d.destroy();messagebox.showinfo(a,t,parent=self.root)
  box.bind('<Double-Button-1>',read_notice);self.button(b,'Leggi notifica',read_notice).pack(fill='x',pady=2)
  self.button(b,'Cancella cronologia',lambda:(self.notifications.clear(),d.destroy(),self.draw_panels())).pack(fill='x',pady=6);self.button(b,'Attiva / disattiva Focus',self.toggle_focus).pack(fill='x')
 def toggle_focus(self):self.focus=not self.focus;prefs['focus']=self.focus;save();self.show_notifications()
 def audio_tick(self):
  if self.closed:return
  if not getattr(self,'audio_pending',False):
   self.audio_pending=True
   def done(r,e):
    self.audio_pending=False
    if not e and r is not None:self.audio_cache=r
   self.async_call(audio_state,done)
  self.root.after(1800,self.audio_tick)
 def audio(self):
  d,b=self.dialog('Audio','',width=390,height=452);status=self.status(b,'Lettura volume…');lst=GlassList(b,height=3);lst.pack(fill='both',expand=True,pady=4);scale=GlassSlider(b,from_=0,to=150);scale.pack(fill='x',pady=4);scale.enable(False);state=[None];ids=[];busy=[False];drag=[False]
  def render(r):
   if not r or not d.winfo_exists():return
   state[0]=r;current=r['current'];newids=[v['id'] for v in r['sinks']]
   if newids!=ids:
    ids[:]=newids;lst.delete(0,'end')
    for v in r['sinks']:lst.insert('end',v['label'])
    if r['default'] in ids:lst.selection_set(ids.index(r['default']))
   if not drag[0] and not busy[0]:
    v=current.get('volume');status.configure(text=('Uscita: '+current.get('label','')+' · '+('Audio disattivato' if current.get('mute') else str(v)+'%' if v is not None else 'Volume non disponibile')) if ids else 'Nessuna uscita audio rilevata. Verifica che il servizio audio della sessione sia attivo.')
    scale.enable(v is not None)
    if v is not None:
     scale.high=max(100,150 if v>100 else 100,v);scale.set(v)
     if not scale.winfo_manager():scale.pack(fill='x',pady=4,after=status)
  def refresh():
   if not d.winfo_exists():return
   if not busy[0]:
    if self.audio_cache is not None:render(self.audio_cache)
   d.after(500,refresh)
  def perform(action,value=None):
   if busy[0] or not state[0] or not state[0]['backend']:return
   if action=='volume' and not scale.enabled:return
   args=audio_command(state[0],action,value)
   if not args:return
   busy[0]=True
   def worker():
    result=run(args,5)
    # Move streams already playing to the selected output where Pulse-compatible.
    if action=='select' and result[0]==0 and state[0]['backend']=='pactl':
     for line in run(['pactl','list','short','sink-inputs'])[1].splitlines():
      v=line.split()
      if v and v[0].isdigit():run(['pactl','move-sink-input',v[0],value],3)
    return result,audio_state()
   def done(r,e):
    busy[0]=False
    if e or not r:return
    self.audio_cache=r[1]
    if d.winfo_exists():
     render(r[1])
     if r[0][0]:status.configure(text='Operazione non riuscita: '+(r[0][2] or r[0][1]))
   self.async_call(worker,done)
  def release(e=None):
   drag[0]=False
   if scale.enabled:perform('volume',int(scale.get()))
  scale.bind('<Button-1>',lambda e:drag.__setitem__(0,scale.enabled),add='+');scale.bind('<ButtonRelease-1>',release);scale.bind('<KeyRelease>',release)
  def select():
   if lst.curselection() and lst.curselection()[0]<len(ids):perform('select',ids[lst.curselection()[0]])
  self.button(b,'Usa uscita selezionata',select).pack(fill='x',pady=2);self.button(b,'Disattiva / riattiva audio',lambda:perform('mute')).pack(fill='x',pady=2);self.button(b,'Mixer e dispositivi per applicazione',lambda:first(['pavucontrol']) or self.error('Mixer avanzato non disponibile')).pack(fill='x',pady=2)
  if self.audio_cache is not None:render(self.audio_cache)
  def init(r,e):
   if not e:self.audio_cache=r;render(r)
  self.async_call(audio_state,init);refresh()
 def network(self):
  show_graph=bool(self.popup_anchor and self.popup_anchor[0]<self.root.winfo_rootx()+self.w/2)
  d,b=self.dialog('Wi-Fi','Connessione wireless · '+self.ping,width=430,height=608);status=self.status(b,'Rilevamento reti…');graph=tk.Canvas(b,height=66,bg=BG,highlightthickness=0,bd=0);
  if show_graph:graph.pack(fill='x',pady=4)
  def redraw_graph():
   if not graph.winfo_exists():return
   graph.delete('all');w=max(4,graph.winfo_width());h=66;v=self.ping_history;graph._photo=glass_surface(w,h);graph.create_image(0,0,image=graph._photo,anchor='nw');graph.create_text(12,9,anchor='nw',text='Latenza gateway / host · '+self.ping,fill=MUT,font=('Sans',9),width=max(10,w-24));
   if len(v)>1:
    top=max(20,max(v)*1.1);coords=[q for i,n in enumerate(v) for q in (8+i*(w-16)/max(1,len(v)-1),h-7-(h-23)*n/top)];graph.create_line(*coords,fill=CYAN,width=2,smooth=True)
   graph.after(1500,redraw_graph)
  
  if show_graph:graph.after(50,redraw_graph)
  lst=WifiList(b,height=5);lst.pack(fill='both',expand=True)
  networks=[];state={'selected':None,'busy':False,'scan':False,'radio':None}
  hint=tk.Label(b,text='Doppio clic sulla rete per connetterti',bg=BG,fg=MUT,font=('Sans',9),anchor='w',wraplength=310,justify='left');hint.pack(fill='x',pady=(4,2))
  def set_status(text):
   status.configure(text=text)
   if not status.winfo_manager() and hint.winfo_manager():status.pack(fill='x',pady=2,before=hint)
  # The credential field belongs to the existing flyout. No Toplevel, grab,
  # wait_window or nested Tk event loop is involved.
  form=tk.Frame(b,bg=BG,bd=0,padx=1,pady=1)
  caption=GlassText(form,'');caption.card=True;caption.configure(bg=BG);caption.pack(fill='x',pady=(0,6))
  tk.Label(form,text=tr('Inserisci la password di rete'),bg=BG,fg=FG,font=('Sans',10),anchor='w').pack(fill='x')
  fieldrow=tk.Frame(form,bg=BG);fieldrow.pack(fill='x',pady=6)
  password=tk.StringVar(master=d);entry=tk.Entry(fieldrow,textvariable=password,show='•',bg='#1a1739',fg=FG,insertbackground=FG,relief='flat',highlightthickness=1,highlightbackground='#8e50bd',highlightcolor=PURPLE,font=('Sans',11));entry.pack(side='left',fill='x',expand=True,ipady=7)
  visible=tk.BooleanVar(master=d,value=False)
  def toggle_secret():entry.configure(show='' if visible.get() else '•')
  GlassCheck(fieldrow,'Mostra',visible,toggle_secret,eye=True).pack(side='right',padx=(5,0))
  autoconnect=tk.BooleanVar(master=d,value=True);private=tk.BooleanVar(master=d,value=True)
  for txt,var in [('Connetti automaticamente',autoconnect),('Solo per questo utente',private)]:
   GlassCheck(form,txt,var).pack(fill='x',pady=2)
  feedback=tk.Label(form,text='',bg=BG,fg=MUT,font=('Sans',9),anchor='w',justify='left',wraplength=290);feedback.pack(fill='x')
  formbuttons=tk.Frame(form,bg=BG);formbuttons.pack(fill='x',pady=(5,0))
  def alive():return bool(d.winfo_exists())
  def clear_secret():
   password.set('');visible.set(False);entry.configure(show='•')
  def hide_form():
   if state['busy']:return
   clear_secret();form.pack_forget();state['selected']=None;d._keep_open=False;hint.pack(fill='x',pady=(4,2));lst.pack(fill='both',expand=True,before=hint);hint.configure(text='Doppio clic sulla rete per connetterti');connect_button.pack(fill='x',pady=3,after=hint);footer_row.pack(fill='x',pady=2,after=connect_button);lst.focus_set();d._header_text('Reti disponibili')
  def reveal_form():
   if not alive() or not form.winfo_manager():return
   d.update_idletasks()
   d._fit_popup()
   d.lift();entry.focus_force()
  def refresh():
   if state['scan'] or state['busy']:return
   state['scan']=True
   def done(r,e):
    state['scan']=False
    if not alive():return
    if e or not r:set_status('Impossibile leggere le reti Wi-Fi.');return
    set_status((r[0][1] or 'Nessuna interfaccia disponibile') if r[0][0]==0 else 'NetworkManager non disponibile. Controlla il servizio di rete.')
    if len(r)>2 and r[2][0]==0 and r[2][1].strip() in ('enabled','disabled'):
     state['radio']=r[2][1].strip()=='enabled';d._header_switch(state['radio'],radio)
    if r[1][0]:set_status('Ricerca reti non riuscita: '+(r[1][2] or 'verifica Wi-Fi e autorizzazioni'));return
    lst.delete(0,'end');networks.clear();lst.network_meta.clear()
    for line in r[1][1].splitlines():
     x=split_nm(line)
     if len(x)>=4 and x[0]:
      networks.append((x[0],x[2],x[3]));lst.network_meta.append((x[0],x[2],x[3],int(x[1]) if x[1].isdigit() else 0));lst.insert('end',x[0])
    active=next((x[0] for x in networks if x[2]=='*'),None);status.pack_forget();d._header_text('Connesso a '+active if active else 'Reti disponibili')

   self.async_call(lambda:(run(['nmcli','-t','-f','DEVICE,TYPE,STATE','device'],5),run(['nmcli','-t','-f','SSID,SIGNAL,SECURITY,IN-USE','device','wifi','list'],12),run(['nmcli','radio','wifi'],5)),done)
  def start_connection(network,secret=None):
   if state['busy'] or not network:return
   ssid,security,_=network
   state['busy']=True;d._keep_open=True;clear_secret();entry.configure(state='disabled');feedback.configure(text='Connessione in corso…');set_status('Connessione a '+ssid+'…')
   def done(r,e):
    state['busy']=False
    if not alive():return
    entry.configure(state='normal')
    if e or not r or r[0]:
     msg='Connessione non riuscita. '+(str(e) if e else (r[2] or r[1] or 'Verifica password e autorizzazioni.') if r else 'NetworkManager non disponibile.')
     set_status(msg);feedback.configure(text=msg)
     d._keep_open=bool(form.winfo_ismapped())
     if form.winfo_ismapped():d.after_idle(reveal_form)
    else:
     hide_form();set_status('Connesso a '+ssid+(' · '+r[2] if r[2] else ''));d.after(2000,refresh)
   auto=autoconnect.get();only=private.get()
   self.async_call(lambda:wifi_connect(ssid,secret,autoconnect=auto,private=only),done)
  def submit(e=None):
   if state['busy'] or not state['selected']:return 'break'
   secret=password.get()
   if not secret:feedback.configure(text='Inserisci la password della rete.');entry.focus_force();return 'break'
   if '\n' in secret or '\r' in secret:feedback.configure(text='Password non valida.');return 'break'
   start_connection(state['selected'],secret);return 'break'
  self.button(formbuttons,'Annulla',hide_form).pack(side='left',expand=True,fill='x',padx=(0,3));self.button(formbuttons,'Connetti',submit).pack(side='left',expand=True,fill='x',padx=(3,0))
  entry.bind('<Return>',submit)
  def destroyed(e):
   if e.widget==d:password.set('')
  d.bind('<Destroy>',destroyed,add='+')
  def connect(e=None):
   if state['busy']:return 'break'
   if e is not None and getattr(e,'num',None)==1:
    # Double-click must select the actual row, even without a prior single click.
    y=lst.canvasy(e.y);hit=next((i for i,(a,z) in enumerate(lst.rows) if a<=y<=z),None)
    if hit is None:return 'break'
    lst.selection_set(lst.row_indices[hit])
   selection=lst.curselection()
   if not selection or selection[0]>=len(networks):return 'break'
   network=networks[selection[0]];ssid,security,active=network
   if ssid.startswith('-'):set_status('Usa Impostazioni Wi-Fi per questa rete.');return 'break'
   if active=='*':hide_form();set_status('Già connesso a '+ssid);return 'break'
   if '802.1X' in security or 'WPA-EAP' in security:
    hide_form();set_status('Rete aziendale: usa Impostazioni Wi-Fi per configurare identità e certificati.');return 'break'
   if security.strip() in ('','--','NONE','OWE'):
    hide_form();start_connection(network);return 'break'
   clear_secret();state['selected']=network;caption.configure(text=ssid+'\nSicura ('+security+')');feedback.configure(text='');d._keep_open=True
   lst.pack_forget();connect_button.pack_forget();footer_row.pack_forget();status.pack_forget();hint.configure(text='');hint.pack_forget();d._header_text('Connessione a una rete wireless');form.pack(fill='x',pady=3);d.after_idle(reveal_form);return 'break'
  lst.bind('<Double-Button-1>',connect);lst.bind('<Return>',connect)
  connect_button=self.button(b,'Connetti alla rete selezionata',connect);connect_button.pack(fill='x',pady=2)
  row=tk.Frame(b,bg=BG);footer_row=row;row.pack(fill='x',pady=2);self.button(row,'Impostazioni Wi-Fi',lambda:first(['nm-connection-editor']) or set_status('Editor di rete non disponibile')).pack(side='left',expand=True,fill='x',padx=(0,2));self.button(row,'Aggiorna',refresh).pack(side='left',expand=True,fill='x',padx=(2,0))
  def radio():
   if state['busy'] or state['radio'] is None:return
   def done(r,e):
    if not alive():return
    if e or r[0]:set_status('Impossibile modificare lo stato Wi-Fi.');return
    refresh()
   self.async_call(lambda:run(['nmcli','radio','wifi','off' if state['radio'] else 'on'],10),done)
  refresh()
 def bluetooth(self):
  d,b=self.dialog('Bluetooth','Dispositivi e collegamenti BlueZ',width=430,height=490);status=self.status(b,'Lettura dispositivi…');lst=GlassList(b,height=5);lst.pack(fill='both',expand=True,pady=4);devices=[]
  def refresh():
   def done(r,e):
    if e or not d.winfo_exists():return
    status.configure(text=('Bluetooth attivo' if 'Powered: yes' in r[0][1] else 'Bluetooth disattivato o adattatore assente') if r[0][0]==0 else (r[0][2] or 'BlueZ non disponibile'));lst.delete(0,'end');devices.clear()
    for line in r[1][1].splitlines():
     m=re.match(r'Device ([0-9A-Fa-f:]{17}) (.+)',line)
     if m:devices.append(m.group(1));lst.insert('end',m.group(2))
   self.async_call(lambda:(run(['bluetoothctl','show']),run(['bluetoothctl','devices'])),done)
  def select(action):
   if lst.curselection() and lst.curselection()[0]<len(devices):self.cmd(['bluetoothctl',action,devices[lst.curselection()[0]]],status)
  row=tk.Frame(b,bg=BG);row.pack(fill='x',pady=2);self.button(row,'Connetti',lambda:select('connect')).pack(side='left',expand=True,fill='x',padx=(0,3));self.button(row,'Disconnetti',lambda:select('disconnect')).pack(side='left',expand=True,fill='x',padx=(3,0))
  row=tk.Frame(b,bg=BG);row.pack(fill='x',pady=2);self.button(row,'Attiva',lambda:self.cmd(['bluetoothctl','power','on'],status)).pack(side='left',expand=True,fill='x',padx=(0,3));self.button(row,'Disattiva',lambda:self.cmd(['bluetoothctl','power','off'],status)).pack(side='left',expand=True,fill='x',padx=(3,0));self.button(b,'Aggiorna dispositivi',refresh).pack(fill='x',pady=2);self.button(b,'Associa nuovo dispositivo',lambda:first(['blueman-manager']) or self.error('Blueman non disponibile')).pack(fill='x',pady=2);refresh()
 def workspaces(self):
  d,b=self.dialog('Finestre e desktop','Gestione nativa del window manager');lst=GlassList(b,height=10);lst.pack(fill='both',expand=True);wins=self.windows.copy()
  for w in wins:lst.insert('end',f'Desktop {int(w["desk"])+1 if w["desk"].isdigit() else w["desk"]} · {w["name"]}')
  def act():
   if lst.curselection():self.activate_window(wins[lst.curselection()[0]]);d.destroy()
  self.button(b,'Porta in primo piano',act).pack(fill='x',pady=4);lst.bind('<Double-1>',lambda e:act());
  desks=[line.split()[0] for line in run(['wmctrl','-d'])[1].splitlines() if line.split() and line.split()[0].isdigit()]
  if desks:
   row=tk.Frame(b,bg=BG);row.pack(fill='x',pady=3);v=ttk.Combobox(row,state='readonly',values=['Desktop '+str(int(n)+1) for n in desks],width=13);v.current(0);v.pack(side='left',fill='x',expand=True,padx=(0,5));self.button(row,'Vai al desktop',lambda:(self.async_call(lambda:run(['wmctrl','-s',desks[v.current()]])),d.destroy())).pack(side='right',fill='x',expand=True)
 def search(self):
  d,b=self.dialog('Ricerca Orion','Applicazioni installate · Invio per aprire');v=tk.StringVar();entry=ttk.Entry(b,textvariable=v);entry.pack(fill='x',pady=4);lst=GlassList(b,height=8);lst.pack(fill='both',expand=True);found=[]
  def update(*_):
   found[:]=[a for a in self.apps+ [m for x in self.apps for m in x.get('folder',[])] if v.get().casefold() in a['name'].casefold()];lst.delete(0,'end');[lst.insert('end',a['name']) for a in found];
   if found:lst.selection_set(0)
  def pick():return found[lst.curselection()[0]] if lst.curselection() and found else None
  def op():
   a=pick()
   if a:d.destroy();self.open_app(a)
  def pin():
   a=pick()
   if a:
    ps=prefs['pins'];ps.remove(a['id']) if a['id'] in ps else ps.append(a['id']);save();self.draw_panels()
  v.trace_add('write',update);update();entry.focus_set();entry.bind('<Return>',lambda e:op());lst.bind('<Double-1>',lambda e:op());self.button(b,'Apri',op).pack(fill='x');self.button(b,'Fissa / rimuovi dal pannello superiore',pin).pack(fill='x',pady=4)
 def performance(self):
  d,b=self.dialog('Orion Performance','Misure locali · /proc e filesystem');label=self.status(b);old=[None]
  def tick():
   if not d.winfo_exists():return
   try:
    v=[int(x) for x in Path('/proc/stat').read_text().splitlines()[0].split()[1:]];total=sum(v);idle=v[3]+v[4];cpu='—' if old[0] is None else f'{100*(1-(idle-old[0][1])/max(1,total-old[0][0])):.0f}%';old[0]=(total,idle);m=dict((a.split(':')[0],int(a.split()[1])) for a in Path('/proc/meminfo').read_text().splitlines() if len(a.split())>1);disk=shutil.disk_usage('/');label.configure(text=f'CPU: {cpu}\nRAM: {(m["MemTotal"]-m["MemAvailable"])/1024:.0f} / {m["MemTotal"]/1024:.0f} MB\nDisco: {disk.used/2**30:.1f} / {disk.total/2**30:.1f} GB\nCarico: {os.getloadavg()[0]:.2f}\nPing: {self.ping}')
   except Exception as e:label.configure(text=str(e))
   d.after(1000,tick)
  tick();self.button(b,'Gestore processi',lambda:first(['xfce4-taskmanager'],['x-terminal-emulator','-e','top'])).pack(fill='x',pady=5)
 def change_wallpaper(self):
  parent=self.pop if self.pop and self.pop.winfo_exists() else self.root
  parent._modal_child=True
  try:p=filedialog.askopenfilename(parent=parent,filetypes=[('Immagini','*.png *.jpg *.jpeg *.webp *.bmp'),('Tutti i file','*')])
  finally:parent._modal_child=False
  if not p:return
  try:
   with Image.open(p) as im:
    if im.width*im.height>60000000:raise ValueError('Immagine troppo grande')
    image=ImageOps.exif_transpose(im).convert('RGB');image.thumbnail((5120,5120));tmp=CONF/'wallpaper-new.png';image.save(tmp);dest=CONF/'wallpaper.png';tmp.replace(dest)
   prefs['wallpaper']=str(dest);save();self.load_wallpaper();self.draw_desktop()
  except Exception as e:self.error('Sfondo non valido: '+str(e))
 def reset_wallpaper(self):
  prefs['wallpaper']='';save();self.load_wallpaper();self.draw_desktop()
 def personalization(self):
  d,b=self.dialog('Personalizzazione','Aspetto del desktop · modifiche salvate automaticamente',width=480,height=620)
  img=(self.custom if self.custom else self.wallpaper).copy();img.thumbnail((390,72 if self.root.winfo_screenheight()<650 else 112));pic=ImageTk.PhotoImage(img);preview=tk.Label(b,image=pic,bg=BG,bd=0);preview.image=pic;preview.pack(pady=(0,8))
  self.button(b,'Cambia sfondo',lambda:(self.change_wallpaper(),self.personalization())).pack(fill='x',pady=2);self.button(b,'Ripristina sfondo Horizon',lambda:(self.reset_wallpaper(),self.personalization())).pack(fill='x',pady=2)
  fitnames={'cover':'Riempi','contain':'Adatta','stretch':'Estendi'};fitlabel=self.status(b,'Adattamento · '+fitnames.get(prefs.get('wallpaper_fit'),'Riempi'));row=tk.Frame(b,bg=BG);row.pack(fill='x')
  def change_fit(mode):prefs['wallpaper_fit']=mode;save();fitlabel.configure(text='Adattamento · '+fitnames[mode]);self.draw_desktop()
  for mode,name in fitnames.items():self.button(row,name,lambda mode=mode:change_fit(mode)).pack(side='left',expand=True,fill='x',padx=2)
  lab=self.status(b,'Dimensione bolle · '+str(round(float(prefs['bubble_scale'])*100))+'%');size=GlassSlider(b,from_=64,to=100);size.set(float(prefs['bubble_scale'])*100);size.pack(fill='x',pady=6)
  def changed(e):prefs['bubble_scale']=round(float(size.get())/100,2);save();lab.configure(text='Dimensione bolle · '+str(round(float(prefs['bubble_scale'])*100))+'%');self.draw_panels()
  size.bind('<ButtonRelease-1>',changed);size.bind('<KeyRelease>',changed)
  self.button(b,'Gestisci applicazioni fissate',self.search).pack(fill='x',pady=2)
 def settings(self):
  if executable('/usr/bin/orion-settings'):
   if self.pop and self.pop.winfo_exists():self.pop.destroy()
   self.start_app({'id':'orion-settings.desktop','name':'Impostazioni Orion','icon':'orion-settings','class':'orion-settings','file':'/usr/share/applications/orion-settings.desktop'},['/usr/bin/orion-settings']);return
  d,b=self.dialog('Impostazioni Orion','S.B Horizon Italia · Orion Desktop 1.0.26');self.button(b,'Personalizzazione e sfondo',self.personalization).pack(fill='x',pady=2);self.button(b,'Cerca e fissa applicazioni',self.search).pack(fill='x',pady=2);self.button(b,'Monitor di sistema',self.performance).pack(fill='x',pady=2);self.button(b,'Impostazioni finestre e snap',lambda:first(['xfwm4-settings']) or self.error('xfwm4-settings non disponibile')).pack(fill='x',pady=2);self.button(b,'Schermo e monitor',lambda:first(['xfce4-display-settings']) or self.error('Impostazioni schermo non disponibili')).pack(fill='x',pady=2)
  def target():
   d._modal_child=True
   try:x=simpledialog.askstring('Ping','Host/IP (vuoto = gateway locale)',initialvalue=prefs['ping_target'],parent=d)
   finally:d._modal_child=False
   if x is not None:prefs['ping_target']=x.strip();save()
  self.button(b,'Destinazione monitor ping',target).pack(fill='x',pady=2);self.button(b,'Focus: attiva / disattiva',lambda:(self.toggle_focus(),self.settings())).pack(fill='x',pady=2);self.button(b,'Blocca schermo',self.lock).pack(fill='x',pady=2);self.button(b,'Termina sessione',self.exit).pack(fill='x',pady=2)
 def lock(self):
  if not first(['xfce4-screensaver-command','--lock'],['xflock4'],['light-locker-command','-l']):self.error('Nessun blocco schermo disponibile')
 def exit(self):
  self.dismiss_popup();self.close_overlay()
  if self.preview or messagebox.askyesno('Termina sessione','Terminare la sessione Orion? Salva i lavori aperti.',parent=self.root,confirm='Termina sessione'):self.closed=True;self.pool.shutdown(wait=False,cancel_futures=True);self.root.destroy()
if __name__=='__main__':
 preview='--preview' in sys.argv
 lock=None
 if not preview:
  lock=open(CONF/'session.lock','w')
  try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
  except BlockingIOError:sys.exit('Orion Desktop già avviato')
 root=tk.Tk();o=Orion(root,preview);signal.signal(signal.SIGTERM,lambda *_:root.after(0,root.destroy))
 # ORIONPLAY_SUPER_ROUTER_V2
 if not preview and Path('/usr/lib/orion-play/desktop_router.py').is_file():
  try:
   import runpy
   runpy.run_path('/usr/lib/orion-play/desktop_router.py')['install'](o)
  except Exception as e: print('OrionPlay router:',repr(e),file=sys.stderr)
 root.mainloop()
