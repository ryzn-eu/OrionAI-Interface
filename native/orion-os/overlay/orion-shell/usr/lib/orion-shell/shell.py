#!/usr/bin/env python3
"""Native X11 dashboard with independently embedded real xterm terminals."""
import argparse,os,sys,time,platform,shutil,subprocess,shlex,signal,re,tempfile
from pathlib import Path
from collections import deque,OrderedDict
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, simpledialog, font as tkfont
from PIL import Image,ImageDraw,ImageTk,ImageOps
import state
try:
 import horizon_account as horizon
except ImportError:
 horizon=None

from x11 import X11,read_icon,TerminalInput
from terminal_actions import resources
A=Path(__file__).resolve().parent/'assets'; ROOT_HELPER=str(Path(__file__).resolve().parent/'root_access.py'); BG='#0a0a1e'; TEXT='#f3efff'; MUTED='#bdb6d8'; PURPLE='#c38aff'; GREEN='#8ce88a'; BORDER='#4e3b79'; TERM='#0b0b20'

def pct(v):return '—' if v is None else str(max(0,min(100,v)))+'%'

def existing_cwd(p):
 p=os.path.expanduser(p or os.getcwd());return str(Path(p).absolute()) if Path(p).is_dir() else str(Path.home())

def command_args(text):
 a=shlex.split(text)
 if not a:raise ValueError('Inserisci un comando.')
 return a

class Pane:
 def __init__(self,app,title,argv,cwd,hold=False):
  self.app=app;self.title=title;self.argv=list(argv);self.cwd=cwd;self.hold=hold;self.frame=tk.Frame(app,bg=TERM,bd=0,highlightthickness=0);self.proc=None;self.visible=False;self.closed=False;self.started=False;self.finished=False;self.last_rect=None;self.frame.bind('<Configure>',self.resize);self.frame.bind('<Map>',lambda e:self.later(0,self.start));self.frame.bind('<Button-1>',lambda e:self.focus());self.stderr=None;self.fit_job=None;self.jobs=set();self.snapshot_dir=tempfile.TemporaryDirectory(prefix="orion-shell-");self.registered=False;self.snapshot_pending=False
 def later(self,ms,fn):
  if self.closed:return
  job=None
  def invoke():
   self.jobs.discard(job)
   if not self.closed:fn()
  job=self.frame.after(ms,invoke);self.jobs.add(job);return job
 def show(self,rect):
  if self.closed:return
  self.visible=True
  if self.finished:
   self.frame.place_forget();return
  if self.last_rect!=rect or not self.frame.winfo_ismapped():
   x,y,w,h=rect;self.frame.place(x=x,y=y,width=max(1,w),height=max(1,h));self.last_rect=rect
  if not self.started:self.later(0,self.start)
  else:self.later(50,self.fit)
 def hide(self):
  self.visible=False;self.frame.place_forget()
 def start(self):
  if self.started or self.closed or not self.visible or not self.frame.winfo_ismapped():return
  self.started=True;wid=int(self.frame.winfo_id());fs=str(max(8,self.app.cfg['font']-2) if self.title in ('Monitor processi','Log di sistema') else self.app.cfg['font']);colors=['#171628','#ff6f94','#80e990','#f6d875','#8d99ff','#d58dff','#66d8f6','#e1dcec','#797391','#ff94ae','#a4ffac','#fff0a0','#b6beff','#f0b5ff','#9befff','#ffffff']
  cmd=['/usr/bin/xterm','-into',str(wid),'-name','orion-shell-session','-class','OrionShellSession','-T',self.title,'-fa','DejaVu Sans Mono','-fs',fs,'-fg',TEXT,'-bg',TERM,'-cr','#b779ff','-b','7','-bw','0','-sl',str(self.app.cfg['scrollback']),'-u8','-tn','xterm-256color','+sb']
  cmd+=resources(self.app.cfg,Path(self.snapshot_dir.name)/'scrollback')
  for i,c in enumerate(colors):cmd+=['-xrm',f'*color{i}:{c}']
  if self.hold:cmd+=['-hold']
  cmd+=['-e',*self.argv];env={**os.environ,'TERM':'xterm-256color','COLORTERM':'truecolor'}
  try:
   self.stderr=tempfile.TemporaryFile();self.proc=subprocess.Popen(cmd,cwd=self.cwd,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=self.stderr,start_new_session=True)
  except OSError as e:
   self.finished=True;self.app.notice(str(e));self.app.request_draw();return
  self.app.input.register(self,self.app.shortcuts,self.app.cfg['context_menu']);self.registered=True
  self.later(120,self.fit);self.later(350,self.fit);self.later(750,self.fit);self.later(150,self.poll)
 def resize(self,e=None):
  if self.fit_job:
   try:self.frame.after_cancel(self.fit_job);self.jobs.discard(self.fit_job)
   except tk.TclError:pass
  self.fit_job=self.later(25,self.fit)
 def fit(self):
  self.fit_job=None
  if not self.closed and self.visible and self.proc and self.proc.poll() is None:
   self.app.x11.fit(self.frame.winfo_id(),self.frame.winfo_width(),self.frame.winfo_height())
 def focus(self):
  if self.visible and not self.finished and not self.closed:
   self.app.x11.focus(self.frame.winfo_id());self.app.last_pane=self
 def poll(self):
  if self.closed:return
  if self.proc and self.proc.poll() is None:self.later(250,self.poll);return
  self.finished=True;self.frame.place_forget();self.error=''
  if self.stderr:
   self.stderr.seek(0);self.error=self.stderr.read(1800).decode(errors='replace').strip();self.stderr.close();self.stderr=None
  if self.proc and self.proc.returncode and not self.closed:self.app.notice('Terminale: '+(self.error or f'uscita {self.proc.returncode}'))
  self.app.pane_finished(self)
 def close(self):
  if self.closed:return
  self.closed=True
  if self.registered:self.app.input.unregister(self);self.registered=False
  for job in list(self.jobs):
   try:self.frame.after_cancel(job)
   except tk.TclError:pass
  self.jobs.clear()
  if self.proc and self.proc.poll() is None:
   # xterm closes its own PTY, delivering SIGHUP to the session. No process-wide kills.
   try:self.proc.terminate();self.proc.wait(timeout=.25)
   except subprocess.TimeoutExpired:
    self.proc.kill();self.proc.wait()
   except OSError:pass
  if self.stderr:self.stderr.close();self.stderr=None
  self.frame.destroy();self.snapshot_dir.cleanup()

class Session:
 def __init__(self,app,title,argv,cwd,hold=False,aux=False):
  self.title=title;self.cwd=cwd;self.app=app;self.main=Pane(app,title,argv,cwd,hold);self.split=None;self.monitor=None;self.logs=None;self.aux=aux;self.is_root=ROOT_HELPER in argv
  if aux:self.enable_aux()
 def enable_aux(self):
  self.aux=True
  if not self.monitor and (shutil.which('htop') or shutil.which('top')):self.monitor=Pane(self.app,'Monitor processi',[shutil.which('htop') or shutil.which('top')],self.cwd,True)
  if not self.logs and shutil.which('journalctl'):self.logs=Pane(self.app,'Log di sistema',['journalctl','-f','-n','25','--no-pager'],self.cwd,True)
 def all(self):return [p for p in (self.main,self.split,self.monitor,self.logs) if p]
 def hide(self):
  for p in self.all():p.hide()
 def close(self):
  for p in self.all():p.close()

class Shell(tk.Tk):
 def __init__(self,args):
  super().__init__(className='OrionShell');self.args=args;self.title('Orion Shell');self.configure(bg=BG);self.minsize(720,460);sw,sh=self.winfo_screenwidth(),self.winfo_screenheight();self.geometry(args.geometry or f'{min(1440,max(720,sw-32))}x{min(1010,max(460,sh-85))}');self.protocol('WM_DELETE_WINDOW',self.on_close)
  self.cfg=state.load();self.x11=X11();self.input=TerminalInput(self.x11);self.last_pane=None;self.popup=None;self.input_job=None;self.focus_mode=False
  self.shortcuts={('a',5):'assistant',('t',5):'new',('w',5):'close',('f',5):'find',('s',5):'split',('k',5):'palette',('r',5):'root',('m',5):'menu',('Prior',4):'previous',('Next',4):'next',('Return',8):'fullscreen'}
  self.sessions=[];self.index=0;self.closing=False;self.draw_job=None;self.images=OrderedDict();self.icons={};self.fonts={};self.monitor=state.Monitor();self.metrics=self.monitor.read();self.series={k:deque(maxlen=32) for k in ('cpu','ram','disk','net')};self.metric_objects={};self.show_right=None;self.notice_text='';self.status_items={};self.tab_offset=0;self.current_width=0;self.current_height=0;self._button_serial=0
  for k in ('ram','disk'):
   if self.metrics[k] is not None:self.series[k].append(self.metrics[k])
  self.art=Image.open(A/'mountains.jpg').convert('RGB');self.sideart=Image.open(A/'sidebar.jpg').convert('RGB');self.iconphoto(True,tk.PhotoImage(file=str(A/'icon-128.png')));self.icon_values=read_icon(A/'window-icon.argb')
  self.canvas=tk.Canvas(self,bg=BG,highlightthickness=0,bd=0);self.canvas.pack(fill='both',expand=True);self.canvas.bind('<Configure>',lambda e:self.request_draw());self.canvas.bind('<Button-1>',lambda e:None);self.bind('<Control-Shift-T>',lambda e:self.new_local());self.bind('<Control-Shift-W>',lambda e:self.close_tab(self.index));self.bind('<Control-Shift-K>',lambda e:self.palette());self.bind('<Control-Shift-R>',lambda e:self.new_root());self.bind('<Alt-Return>',lambda e:self.toggle_fullscreen());self.bind('<Map>',lambda e:self.after(80,self.publish_icon) if e.widget is self else None)
  self.bind("<FocusIn>",self.restore_terminal_focus,add="+");self.after(150,self.publish_icon);self.after(700,self.publish_icon);self.after(1700,self.publish_icon)
  cwd=existing_cwd(args.working_directory);argv=args.execute or self.local_argv();title=args.title or ('Locale' if not args.execute else Path(args.execute[0]).name);self.add_session(title,argv,cwd,args.hold,aux=not args.root and not args.execute and not args.no_aux and self.cfg['aux'],remember=False);self.after(400,self.tick);self.input_job=self.after(30,self.input_tick)
  if args.root:self.after(450,self.new_root)
 def publish_icon(self):
  if self.closing:return
  w=self.winfo_id();wrapper=self.x11.children(w)[0];self.x11.publish(w,self.icon_values)
  if wrapper and wrapper!=self.x11.root:self.x11.publish(wrapper,self.icon_values)
 def persist(self):
  try:state.save(self.cfg)
  except OSError as e:self.notice(str(e))
 def current(self):return self.sessions[self.index] if self.sessions and self.index<len(self.sessions) else None
 def local_argv(self):
  s=self.cfg['shell'];return [sys.executable,str(Path(__file__).parent/'welcome.py'),s] if self.cfg['welcome'] else [s,'-l']
 def add_session(self,title,argv,cwd=None,hold=False,aux=False,remember=False):
  if len(self.sessions)>=24:self.notice('Limite: 24 sessioni aperte.');return
  if not argv:return
  for s in self.sessions:s.hide()
  session=Session(self,title,argv,existing_cwd(cwd or self.working_directory()),hold,aux);self.sessions.append(session);self.index=len(self.sessions)-1
  if remember:
   # Store only explicitly launched command strings, not typed shell history or SSH passwords.
   item={'title':title,'argv':list(argv),'cwd':session.cwd};self.cfg['recent']=[item]+[x for x in self.cfg['recent'] if isinstance(x,dict) and x.get('argv')!=item['argv']];self.cfg['recent']=self.cfg['recent'][:20];self.persist()
  self.request_draw();self.focus_later(session.main);return session
 def new_local(self):self.add_session('Locale',self.local_argv(),self.working_directory(),aux=False)
 def new_root(self):
  # Keep the application unprivileged; start a separate PAM-authenticated PTY.
  self.add_session('Root · admin',[sys.executable,ROOT_HELPER],str(Path.home()),hold=False,aux=False,remember=False)
 def select_tab(self,i):
  if 0<=i<len(self.sessions):
   if self.current():self.current().hide()
   self.index=i;self.request_draw();self.focus_later(self.current().main)
 def close_tab(self,i,ask=True):
  if not 0<=i<len(self.sessions):return
  s=self.sessions[i]
  if ask and self.cfg['confirm_close'] and any(p.proc and p.proc.poll() is None for p in s.all()) and not messagebox.askyesno('Chiudi sessione',f'Chiudere {s.title} e terminare i processi del terminale?',parent=self):return
  s.close();del self.sessions[i]
  if not self.sessions:self.on_close(False);return
  self.index=max(0,min(self.index-(i<self.index),len(self.sessions)-1));self.request_draw();self.focus_later(self.current().main)
 def pane_finished(self,p):
  if self.closing:return
  for i,s in enumerate(self.sessions):
   if p is s.main and not s.split and not p.hold and not (p.proc and p.proc.returncode):
    self.close_tab(i,False);return
  self.request_draw()
 def restart_pane(self,s,key):
  p=getattr(s,key)
  if p:p.close();setattr(s,key,Pane(self,p.title,p.argv,p.cwd,p.hold));self.request_draw()
 def split_view(self):
  s=self.current()
  if not s:return
  if s.split:
   if messagebox.askyesno('Split view','Chiudere il terminale secondario?',parent=self):s.split.close();s.split=None
  else:s.split=Pane(self,'Locale · Split',self.local_argv(),self.working_directory())
  self.request_draw()
  if s.split:self.focus_later(s.split)
 def toggle_aux(self):
  s=self.current()
  if not s:return
  if s.aux:
   s.aux=False
   for p in (s.monitor,s.logs):
    if p:p.hide()
  else:s.enable_aux()
  self.request_draw()
 def close_pane(self,s,key):
  p=getattr(s,key)
  if p and messagebox.askyesno('Chiudi pannello','Terminare questa sessione?',parent=self):p.close();setattr(s,key,None);self.request_draw()
 def run_tool(self,argv,title,hold=True):
  if not shutil.which(argv[0]) and not (Path(argv[0]).is_file() and os.access(argv[0],os.X_OK)):
   messagebox.showinfo('Orion Shell',f'{argv[0]} non è installato. Installa lo strumento dai repository Debian se ti serve.',parent=self);return
  self.add_session(title,argv,hold=hold,remember=True)
 def run_script(self):
  p=filedialog.askopenfilename(parent=self,title='Seleziona script da eseguire',filetypes=[('Script shell','*.sh'),('Tutti i file','*')]);
  if p and messagebox.askyesno('Esegui script',f'Eseguire con bash?\n{p}',parent=self):self.run_tool(['/bin/bash',p],Path(p).name)
 def launch_ssh(self,p):
  try:argv=state.ssh_args(p['user'],p['host'],p['port']);self.run_tool(argv,p['name'],False)
  except (ValueError,TypeError,KeyError) as e:messagebox.showerror('SSH',str(e),parent=self)
 def notice(self,t):self.notice_text=str(t)[:100];self.request_draw()
 def on_close(self,ask=True):
  if self.closing:return
  if ask and self.cfg['confirm_close'] and any(p.proc and p.proc.poll() is None for s in self.sessions for p in s.all()) and not messagebox.askyesno('Orion Shell','Chiudere Orion Shell e terminare le sessioni aperte?',parent=self):return
  self.closing=True
  if self.input_job:self.after_cancel(self.input_job);self.input_job=None
  for s in list(self.sessions):s.close()
  self.x11.close();self.destroy()
 def active_grab(self):
  try:return self.grab_current()
  except (KeyError,tk.TclError):return True
 def focus_later(self,p,attempt=0):
  def focus():
   if self.closing or p.closed or self.current() is None or p not in self.current().all():return
   if self.active_grab():return
   wrapper=self.x11.children(self.winfo_id())[0];f=self.input.focused()
   if not self.input.inside(f,wrapper):
    if attempt<8:self.focus_later(p,attempt+1)
    return
   # Respect a user's explicit selection of another live pane.
   for q in self.current().all():
    if q is not p and q.visible and self.input.inside(f,q.frame.winfo_id()):return
   if p.visible and self.x11.children(p.frame.winfo_id())[1]:p.focus()
   elif attempt<12:self.focus_later(p,attempt+1)
  if not self.closing:self.after(100,focus)
 def restore_terminal_focus(self,e):
  if self.closing or e.widget not in (self,self.canvas) or self.active_grab():return
  p=self.active_pane()
  if p:self.focus_later(p)
 def toggle_fullscreen(self):
  p=self.active_pane();self.attributes('-fullscreen',not bool(self.attributes('-fullscreen')))
  if p:self.focus_later(p)
 def toggle_focus_mode(self):
  p=self.active_pane();self.focus_mode=not self.focus_mode;self.request_draw()
  if p and p in (self.current().main,self.current().split):self.focus_later(p)
 def clear_history(self,p):
  if messagebox.askyesno('Reset terminale','Svuotare la cronologia e resettare il terminale? L’applicazione interattiva in corso potrebbe perdere la visualizzazione.',parent=self):self.terminal_action(p,'clear_history')
 def active_pane(self):
  s=self.current()
  if not s:return None
  focused=self.input.focused()
  for p in s.all():
   if p.visible and not p.finished and self.input.inside(focused,p.frame.winfo_id()):self.last_pane=p;return p
  if self.last_pane in s.all() and self.last_pane.visible and not self.last_pane.closed and not self.last_pane.finished:return self.last_pane
  return next((p for p in s.all() if p.visible and not p.finished),None)
 def working_directory(self):
  s=self.current();p=self.active_pane()
  # Local shell cwd, not the cwd of arbitrary remote commands. /proc is
  # consulted only for descendants of our own xterm process.
  if p and p.proc and p.proc.poll() is None:
   try:
    ids=state.child_pids(p.proc.pid)
    for child in ids:
     if child.isdigit():
      candidate=os.readlink('/proc/'+child+'/cwd')
      if os.path.isdir(candidate):return candidate
   except OSError:pass
  return s.cwd if s else existing_cwd(None)
 def input_tick(self):
  if self.closing:return
  try:
   for p,action,pos in list(self.input.events()):
    if self.closing:break
    if self.current() is None or p not in self.current().all():continue
    self.last_pane=p
    if self.active_grab() and self.active_grab() is not self and self.active_grab() is not self.popup:continue
    if action=='assistant':self.assistant()
    elif action=='menu':self.terminal_menu(p,pos)
    elif action=='new':self.new_local()
    elif action=='close':self.close_tab(self.index)
    elif action=='split':self.split_view()
    elif action=='palette':self.palette()
    elif action=='root':self.new_root()
    elif action=='find':self.capture(p)
    elif action=='previous':self.select_tab((self.index-1)%len(self.sessions))
    elif action=='next':self.select_tab((self.index+1)%len(self.sessions))
    elif action=='fullscreen':self.toggle_fullscreen()
  finally:
   if not self.closing:self.input_job=self.after(30,self.input_tick)
 def assistant(self,text=''):
  try:
   from orion_assist import show
   show('Orion Shell',name=Path(self.working_directory()).name,text=text,toggle=not bool(text))
  except (ImportError,OSError):self.notice('Orion AI non è disponibile. Controlla gli aggiornamenti in Horizon Store.')
 def terminal_menu(self,p=None,pos=None):
  p=p or self.active_pane()
  if not p or not p.visible or p.finished:return
  self.last_pane=p
  if self.popup:
   try:self.popup.unpost();self.popup.destroy()
   except tk.TclError:pass
  m=tk.Menu(self,tearoff=False,bg='#181530',fg=TEXT,activebackground='#6135a0',activeforeground='white',borderwidth=1,relief='solid',font=('DejaVu Sans',11));self.popup=m
  for title,key,acc in [('Copia','copy','Ctrl+Shift+C'),('Incolla','paste','Ctrl+V / Ctrl+Shift+V'),('Incolla selezione','primary','Ctrl+Shift+Ins')]:m.add_command(label=title,accelerator=acc,command=lambda k=key:self.terminal_action(p,k))
  m.add_separator();m.add_command(label='Apri Orion AI',accelerator='Ctrl+Shift+A',command=self.assistant)
  m.add_command(label='Spiega le ultime 16 righe con Orion AI…',command=lambda:self.capture(p,assistant=True))
  m.add_separator();m.add_command(label='Cerca nello storico…',accelerator='Ctrl+Shift+F',command=lambda:self.capture(p));m.add_command(label='Esporta testo terminale…',command=lambda:self.capture(p,True));m.add_separator()
  for title,key in [('Ingrandisci caratteri','zoom_in'),('Riduci caratteri','zoom_out'),('Inizio cronologia','top'),('Fine cronologia','bottom')]:m.add_command(label=title,command=lambda k=key:self.terminal_action(p,k))
  m.add_command(label='Svuota cronologia e resetta terminale…',command=lambda:self.clear_history(p));m.add_command(label='Modalità concentrata',command=self.toggle_focus_mode);m.add_command(label='Schermo intero / ripristina',accelerator='Alt+Invio',command=self.toggle_fullscreen);m.add_separator();m.add_command(label='Nuova scheda',accelerator='Ctrl+Shift+T',command=self.new_local);m.add_command(label='Accesso Root…',accelerator='Ctrl+Shift+R',command=self.new_root);m.add_command(label='Split view',accelerator='Ctrl+Shift+S',command=self.split_view);m.add_command(label='Chiudi scheda',accelerator='Ctrl+Shift+W',command=lambda:self.close_tab(self.index));m.add_command(label='Impostazioni',command=self.settings)
  xx,yy=pos or (p.frame.winfo_rootx()+18,p.frame.winfo_rooty()+12)
  try:m.tk_popup(xx,yy)
  finally:
   try:m.grab_release()
   except tk.TclError:pass
 def terminal_action(self,p,action,done=None):
  if not p or p.closed or not p.visible or p.finished:return
  self.last_pane=p
  # Native xterm actions retain its bracketed-paste protocol. Don't send
  # arbitrary strings or Return, and never turn on allowSendEvents.
  keys={'copy':('Control_L','Shift_L','F10'),'paste':('Control_L','Shift_L','F11'),'primary':('Control_L','Shift_L','Insert'),'zoom_in':('Shift_L','KP_Add'),'zoom_out':('Shift_L','KP_Subtract'),'top':('Control_L','Shift_L','Home'),'bottom':('Control_L','Shift_L','End'),'snapshot':('Control_L','Shift_L','F12'),'clear_history':('Control_L','Shift_L','F9')}
  if action not in keys:return
  def send(attempt=0):
   if self.closing or p.closed or not p.visible or self.current() is None or p not in self.current().all():
    if done:done(False)
    return
   # A menu may briefly own focus. Only return focus if it still belongs to
   # Orion's window (or an Orion menu). Do not type into other applications.
   f=self.input.focused();wrapper=self.x11.children(self.winfo_id())[0];allowed=self.input.inside(f,wrapper)
   if not allowed and f in (0,1) and self.popup:
    # A dismissed menu can momentarily drop focus before the WM restores it.
    if attempt<7:self.after(65,lambda:send(attempt+1));return
   if not allowed and self.popup:
    try:allowed=self.input.inside(f,self.popup.winfo_id())
    except tk.TclError:pass
   if not allowed:
    self.notice('Terminale non in primo piano: operazione annullata.')
    if done:done(False)
    return
   if self.input.chord(p,keys[action]):
    if action.startswith('zoom'):p.later(100,p.fit);p.later(350,p.fit)
    if done:done(True)
   elif attempt<7:self.after(65,lambda:send(attempt+1))
   else:
    self.notice('Scorciatoia non disponibile: rilascia i tasti e riprova.')
    if done:done(False)
  self.after(90,send)
 def capture(self,p=None,export=False,assistant=False):
  p=p or self.active_pane()
  if not p or p.closed or p.finished or p.snapshot_pending:return
  directory=Path(p.snapshot_dir.name)
  for f in directory.glob('scrollback*'):
   if f.is_file():f.unlink(missing_ok=True)
  p.snapshot_pending=True;started=time.monotonic();last=[None,0]
  def failed():
   p.snapshot_pending=False;self.notice('Impossibile acquisire la cronologia del terminale.');messagebox.showwarning('Orion Shell','Impossibile acquisire la cronologia. Riprova con il terminale attivo.',parent=self)
  def check():
   if self.closing or p.closed:return
   try:
    files=[f for f in directory.glob('scrollback*') if f.is_file()]
    if files:
     f=max(files,key=lambda q:q.stat().st_mtime_ns);size=f.stat().st_size
     if last[0]==size:
      last[1]+=1
      if last[1]>=2:
       # Snapshot is explicitly requested, read once, then destroy temporary file.
       with f.open('rb') as src:raw=src.read(32*1024*1024+1)
       for item in files:item.unlink(missing_ok=True)
       p.snapshot_pending=False
       if len(raw)>32*1024*1024:self.notice('Cronologia limitata a 32 MiB.')
       text=raw[:32*1024*1024].decode('utf-8',errors='replace')
       if assistant:self.assistant('\n'.join(text.rstrip().splitlines()[-16:])[-4000:])
       elif export:self.export_text(text)
       else:self.history_view(text,p.title)
       return
     else:last[:]=[size,0]
   except OSError:pass
   if time.monotonic()-started>5:failed()
   else:self.after(90,check)
  self.terminal_action(p,'snapshot',lambda ok:self.after(100,check) if ok else failed())
 def export_text(self,text):
  path=filedialog.asksaveasfilename(parent=self,title='Esporta testo del terminale',defaultextension='.txt',filetypes=[('Testo','*.txt'),('Tutti i file','*')]);
  if path:
   try:
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600)
    with os.fdopen(fd,'w',encoding='utf-8') as f:f.write(text)
   except OSError as e:messagebox.showerror('Esporta',str(e),parent=self)
 def history_view(self,text,title):
  d,b=self.dialog('Cronologia · '+title,820,570);self.dlabel(b,'Testo visibile e cronologia conservata dal motore, acquisiti su richiesta.').pack(fill='x');r=tk.Frame(b,bg='#15142d');r.pack(fill='x',pady=8);e=self.entry(r);e.pack(side='left',fill='x',expand=True,ipady=6);status=self.dlabel(r,'');status.pack(side='right',padx=8)
  content=tk.Frame(b,bg='#15142d');content.pack(fill='both',expand=True);scroll=ttk.Scrollbar(content);scroll.pack(side='right',fill='y');t=tk.Text(content,bg=TERM,fg=TEXT,insertbackground='white',selectbackground='#653f9b',font=('DejaVu Sans Mono',10),wrap='none',relief='flat',yscrollcommand=scroll.set);t.pack(side='left',fill='both',expand=True);scroll.config(command=t.yview);t.insert('1.0',text);t.config(state='disabled');t.tag_configure('match',background='#7443a7',foreground='white');t.tag_configure('current',background='#d39a45',foreground='#08091e');matches=[];at=[-1]
  def find(reset=False,delta=1):
   if reset:
    matches.clear();at[0]=-1;t.tag_remove('match','1.0','end');q=e.get();i='1.0';count=tk.IntVar()
    if q:
     while len(matches)<10000:
      i=t.search(q,i,stopindex='end',nocase=True,count=count)
      if not i or not count.get():break
      end=f'{i}+{count.get()}c';matches.append((i,end));t.tag_add('match',i,end);i=end
   t.tag_remove('current','1.0','end')
   if matches:
    at[0]=(at[0]+delta)%len(matches);i,end=matches[at[0]];t.tag_add('current',i,end);t.see(i);status.config(text=f'{at[0]+1}/{len(matches)}')
   else:status.config(text='0 risultati')
  self.dbtn(r,'‹',lambda:find(False,-1)).pack(side='left',padx=3);self.dbtn(r,'›',lambda:find(False,1)).pack(side='left');e.bind('<KeyRelease>',lambda ev:find(True) if ev.keysym!='Return' else None);e.bind('<Return>',lambda ev:find(False));e.bind('<Shift-Return>',lambda ev:find(False,-1));self.dbtn(b,'Esporta testo…',lambda:self.export_text(text)).pack(anchor='e',pady=8);e.focus_set()
 def request_draw(self):
  if self.closing:return
  if self.draw_job:
   try:self.after_cancel(self.draw_job)
   except tk.TclError:pass
  self.draw_job=self.after(32,self.draw)
 def f(self,size,bold=False,mono=False):
  key=(size,bold,mono)
  if key not in self.fonts:self.fonts[key]=tkfont.Font(family='DejaVu Sans Mono' if mono else 'DejaVu Sans',size=-int(size),weight='bold' if bold else 'normal')
  return self.fonts[key]
 def trunc(self,text,width,size=12,bold=False,mono=False):
  text=str(text);f=self.f(size,bold,mono)
  if f.measure(text)<=width:return text
  if width<12:return ''
  while text and f.measure(text+'…')>width:text=text[:-1]
  return text+'…'
 def text(self,x,y,t,size=12,color=TEXT,bold=False,anchor='w',tag='',width=None,mono=False):
  if width is not None:t=self.trunc(t,width,size,bold,mono)
  return self.canvas.create_text(x,y,text=t,fill=color,font=self.f(size,bold,mono),anchor=anchor,tags=(tag,) if tag else ())
 def img(self,name,color,size):
  key=(name,color,size)
  if key not in self.icons:
   path=A/f'{name}-{color}.png';p=Image.open(path if path.exists() else A/'terminal-lilac.png').convert('RGBA');self.icons[key]=ImageTk.PhotoImage(p.resize((size,size),Image.Resampling.LANCZOS))
  return self.icons[key]
 def ico(self,x,y,name,size=22,color='lilac',tag=''):
  return self.canvas.create_image(x,y,image=self.img(name,color,size),anchor='center',tags=(tag,) if tag else ())
 def skin(self,w,h,kind):
  key=(w,h,kind);im=self.images.get(key)
  if im is not None:self.images.move_to_end(key);return im
  if kind=='transparent':
   p=ImageTk.PhotoImage(Image.new('RGBA',(max(1,w),max(1,h)),(0,0,0,0)));self.images[key]=p;return p
  palettes={'card':('#211d40','#11122b','#514175'),'panel':('#191833','#101127','#51416e'),'terminal':('#221a41','#0b0b20','#70508c'),'quick':('#342358','#181831','#6c4a99'),'active':('#7540ba','#33224e','#cc8aff'),'tab':('#272044','#16162d','#59427b'),'sidebar':('#1b1935','#2a174c','#6a4b8c'),'header':('#2d2447','#151329','#6b4c91'),'soft':('#2d234c','#191831','#6c4c93'),'bar':('#251d44','#15152f','#5b487b')}
  a,b,edge=palettes.get(kind,palettes['card']);r=12 if kind!='tab' else 9;w=max(1,w);h=max(1,h)
  rgb=lambda s:tuple(bytes.fromhex(s[1:]));a0=rgb(a);b0=rgb(b);g=Image.linear_gradient('L').resize((w,h));im=ImageOps.colorize(g,a0,b0).convert('RGBA')
  if kind=='header':
   art=ImageOps.fit(self.art,(w,h),centering=(.5,.52)).convert('RGBA');im=Image.blend(art,im,.23)
  elif kind=='sidebar':
   art_h=min(max(100,int(h*.24)),h);art=ImageOps.fit(self.sideart,(w,art_h)).convert('RGBA');mask=Image.linear_gradient('L').resize((w,art_h));im.paste(art,(0,h-art_h),mask)
  m=Image.new('L',(w,h));d=ImageDraw.Draw(m);d.rounded_rectangle((0,0,w-1,h-1),radius=min(r,w//2,h//2),fill=255);im.putalpha(m);d=ImageDraw.Draw(im);d.rounded_rectangle((0,0,w-1,h-1),radius=min(r,w//2,h//2),outline=edge,width=1)
  if kind=='active' and w>6 and h>6:d.rounded_rectangle((2,2,w-3,h-3),radius=min(r-2,w//2,h//2),outline='#a96fe9',width=1)
  p=ImageTk.PhotoImage(im);self.images[key]=p
  while len(self.images)>95:self.images.popitem(last=False)
  return p
 def card(self,x,y,w,h,kind='card',tag=''):
  w=int(w);h=int(h)
  if w<2 or h<2:return
  im=self.skin(w,h,kind);self.draw_refs.append(im);return self.canvas.create_image(int(x),int(y),image=im,anchor='nw',tags=(tag,) if tag else ())
 def hit(self,tag,fn):
  self.canvas.tag_bind(tag,'<Button-1>',lambda e:fn());self.canvas.tag_bind(tag,'<Enter>',lambda e:self.canvas.configure(cursor='hand2'));self.canvas.tag_bind(tag,'<Leave>',lambda e:self.canvas.configure(cursor=''))
 def tag(self):self._button_serial+=1;return 'b'+str(self._button_serial)
 def button(self,x,y,w,h,label,fn,icon=None,kind='quick',small=False):
  tag=self.tag();self.card(x,y,w,h,kind,tag)
  if icon and not small:
   self.ico(x+w/2,y+min(25,h*.28),icon,min(25,max(16,int(h*.31))),tag=tag);self.text(x+w/2,y+h*.68,label,12,TEXT,True,'center',tag,width=w-8)
  elif icon:
   self.ico(x+16,y+h/2,icon,18,tag=tag);self.text(x+30,y+h/2,label,11,TEXT,False,'w',tag,width=w-35)
  else:self.text(x+w/2,y+h/2,label,12,TEXT,True,'center',tag,width=w-6)
  self.hit(tag,fn)
 def dot(self,x,y,color=GREEN,r=4,tag=''):self.canvas.create_oval(x-r,y-r,x+r,y+r,fill=color,outline='',tags=(tag,) if tag else ())
 def line(self,x,y,x2,y2,color='#3a2f5c'):self.canvas.create_line(x,y,x2,y2,fill=color)
 def draw(self):
  self.draw_job=None
  if self.closing:return
  c=self.canvas;w=c.winfo_width();h=c.winfo_height()
  if w<100 or h<100:return
  self.current_width=w;self.current_height=h;c.delete('all');self.draw_refs=[];self._button_serial=0;self.metric_objects={};self.status_items={};self.canvas.configure(cursor='')
  compact=w<1150;sidebar=0 if self.focus_mode else 58 if compact else 171;right_on=(w>=1180) if self.show_right is None else self.show_right;right_on=right_on and w>=960 and h>=650 and not self.focus_mode;right=290 if right_on else 0;pad=7;head=64;bottom=40;body_y=head+7;body_h=h-body_y-bottom-6;cx=sidebar+pad*2;cw=w-cx-(right+pad*2 if right else pad);status_y=h-bottom
  self.card(5,4,w-10,head-5,'header');self.draw_header(w,head,compact)
  if sidebar:self.draw_sidebar(5,body_y,sidebar,body_h,compact)
  if right:self.draw_right(w-right-pad,body_y,right,body_h)
  s=self.current();self.draw_tabs(cx,body_y,cw)
  qy=body_y+43;qh=0 if self.focus_mode else 76 if h>=730 else 53
  if qh:self.draw_quick(cx,qy,cw,qh)
  ty=qy+qh+(9 if qh else 0);th=status_y-7-ty
  if s:
   aux=s.aux and (s.monitor or s.logs) and th>=310 and not self.focus_mode;lower=max(118,min(210,int(th*.29))) if aux else 0;mh=th-(lower+6 if aux else 0)
   if s.split:
    half=(cw-6)//2;self.draw_pane(s,'main',cx,ty,half,mh);self.draw_pane(s,'split',cx+half+6,ty,cw-half-6,mh)
   else:self.draw_pane(s,'main',cx,ty,cw,mh)
   if aux:
    ly=ty+mh+6;keys=[k for k in ('monitor','logs') if getattr(s,k)]
    for i,k in enumerate(keys):
     pw=(cw-6)//2 if len(keys)==2 else cw;px=cx+i*(pw+6);self.draw_pane(s,k,px,ly,pw if i==0 else cw-pw-6,lower)
   else:
    for p in (s.monitor,s.logs):
     if p:p.hide()
  self.draw_status(5,status_y,w-10,bottom-5);self.update_metrics()
 def draw_header(self,w,h,compact):
  # Window manager owns minimize/maximize/close; no duplicate controls.
  self.ico_app(28,32,43);self.text(58,22,'Shell',24,TEXT,True);self.text(59,43,'Orion OS',12,'#e1d9ee');sx=190 if not compact else 160;sw=min(565,max(200,w-sx-325));sx=max(sx,(w-sw)//2-70);tag=self.tag();self.card(sx,14,sw,36,'soft',tag);self.ico(sx+22,32,'search',19,'white',tag);self.text(sx+43,32,'Cerca azioni, sessioni e comandi…',13,MUTED,tag=tag,width=sw-60);self.hit(tag,self.palette)
  tag=self.tag();self.card(w-305,14,103,36,'soft',tag)
  if 'assistant' not in self.icons:self.icons['assistant']=ImageTk.PhotoImage(Image.open(A/'orion-ai.png').resize((27,27),Image.Resampling.LANCZOS))
  self.canvas.create_image(w-284,32,image=self.icons['assistant'],tags=(tag,))
  self.text(w-266,32,'Orion AI',12,'#e1edff',True,'w',tag);self.hit(tag,self.assistant)
  self.button(w-193,14,109,36,'Root',self.new_root,icon='lock',kind='soft',small=True);tag=self.tag();self.ico(w-63,32,'bell',22,'white',tag);self.hit(tag,self.notifications);tag=self.tag();self.ico(w-28,32,'settings',23,'white',tag);self.hit(tag,self.settings)
 def ico_app(self,x,y,size):
  key=('app','',size)
  if key not in self.icons:self.icons[key]=ImageTk.PhotoImage(Image.open(A/'orion-shell.png').resize((size,size),Image.Resampling.LANCZOS))
  self.canvas.create_image(x,y,image=self.icons[key])
 def draw_sidebar(self,x,y,w,h,compact):
  self.card(x,y,w,h,'sidebar');items=[('Sessioni','terminal',self.sessions_dialog),('Accesso Root','lock',self.new_root),('Preferiti','star',self.snippets_dialog),('SSH','ssh',self.profiles_dialog),('Container','box',lambda:self.run_tool(['docker','ps'],'Docker')),('Script','code',self.run_script),('Log','log',lambda:self.run_tool(['journalctl','-f','-n','40'],'Log')),('Monitor','monitor',lambda:self.run_tool([shutil.which('htop') or 'top'],'Monitor',False)),('Impostazioni','settings',self.settings)]
  rh=45 if h>660 else max(25,min(39,(h-20)//len(items)))
  for i,(name,ic,fn) in enumerate(items):
   yy=y+10+i*rh;tag=self.tag();self.card(x+7,yy,w-14,rh-5,'active' if i==0 else 'transparent',tag);self.ico(x+27 if not compact else x+w/2,yy+(rh-5)/2,ic,22,'white' if i else 'lilac',tag)
   if not compact:self.text(x+48,yy+(rh-5)/2,name,13,TEXT,i==0,tag=tag,width=w-52)
   self.hit(tag,fn)
  if not compact and h>700:
   py=y+h-295;self.card(x+10,py,w-20,153,'soft');self.ico(x+w/2,py+34,'mountain',43,'lilac');self.text(x+w/2,py+68,'Orion OS Shell',14,TEXT,True,'center');self.text(x+18,py+91,'Terminale avanzato',12,MUTED);self.text(x+18,py+110,'per sviluppatori',12,MUTED);self.text(x+18,py+128,'e sysadmin',12,MUTED)
 def draw_tabs(self,x,y,w):
  self.card(x,y,w,37,'panel');n=len(self.sessions);limit=max(1,int((w-52)/117));start=max(0,min(self.index-limit+1,n-limit));start=max(0,start);shown=list(enumerate(self.sessions))[start:start+limit];tw=min(160,max(95,int((w-49)/max(1,len(shown)))));xx=x+4
  for i,s in shown:
   tag=self.tag();self.card(xx,y+3,tw-3,31,'active' if i==self.index else 'tab',tag);self.ico(xx+16,y+18,'lock' if s.is_root else 'terminal',16,'pink' if s.is_root else 'lilac',tag=tag);self.text(xx+30,y+18,s.title,12,TEXT,i==self.index,tag=tag,width=tw-57);self.hit(tag,lambda i=i:self.select_tab(i));tag=self.tag();self.text(xx+tw-15,y+18,'×',16,TEXT,False,'center',tag);self.hit(tag,lambda i=i:self.close_tab(i));xx+=tw
  self.button(min(xx,x+w-42),y+3,35,31,'+',self.new_local,kind='tab')
 def draw_quick(self,x,y,w,h):
  entries=[('Nuova sessione','terminal',self.new_local),('SSH rapido','ssh',self.profiles_dialog),('Split view','split',self.split_view),('Esegui script','play',self.run_script),('Git','git',lambda:self.run_tool(['git','status'],'Git')),('Docker','docker',lambda:self.run_tool(['docker','ps'],'Docker')),('Log di sistema','log',lambda:self.run_tool(['journalctl','-f','-n','40'],'Log',False)),('Monitor risorse','monitor',self.open_monitor)]
  gap=6;tile=(w-(len(entries)-1)*gap)//len(entries)
  for i,(t,ic,fn) in enumerate(entries):
   xx=x+i*(tile+gap);tag=self.tag();ww=tile if i<len(entries)-1 else x+w-xx;self.card(xx,y,ww,h,'active' if i==0 else 'quick',tag);self.ico(xx+ww/2,y+(22 if h>=65 else 16),ic,23 if h>=65 else 18,'blue' if ic=='docker' else 'lilac',tag)
   if h>=65 and ww>=74:
    parts=t.split(' ',1);self.text(xx+ww/2,y+45,parts[0],12,TEXT,True,'center',tag,width=ww-8)
    if len(parts)>1:self.text(xx+ww/2,y+60,parts[1],11,TEXT,False,'center',tag,width=ww-8)
   else:self.text(xx+ww/2,y+h-12,t,10,TEXT,False,'center',tag,width=ww-6)
   self.hit(tag,fn)
 def draw_pane(self,s,key,x,y,w,h):
  p=getattr(s,key)
  if not p or w<75 or h<60:return
  self.card(x,y,w,h,'terminal');self.line(x+3,y+29,x+w-4,y+29);self.ico(x+17,y+15,'lock' if s.is_root and key=='main' else 'terminal' if key in ('main','split') else 'monitor' if key=='monitor' else 'log',17);self.dot(x+32,y+15,('#ee9acb' if s.is_root and key=='main' else GREEN) if not p.finished else '#ce9b68',3);self.text(x+42,y+15,p.title+(' — '+p.cwd if key in ('main','split') else ''),12,TEXT,False,tag='',width=max(30,w-128))
  tag=self.tag();self.text(x+w-45,y+15,'⋯',20,PURPLE,True,'center',tag);self.hit(tag,lambda p=p:self.terminal_menu(p))
  if key!='main':
   tag=self.tag();self.text(x+w-16,y+15,'×',15,TEXT,anchor='center',tag=tag);self.hit(tag,lambda:self.close_pane(s,key))
  else:
   tag=self.tag();self.ico(x+w-18,y+15,'panel',15,tag=tag);self.hit(tag,self.toggle_aux)
  if p.finished:
   self.text(x+w/2,y+h/2-18,'Sessione terminata' if not getattr(p,'error','') else 'Errore terminale (vedi notifiche)',13,MUTED,True,'center');self.button(x+w/2-65,y+h/2+4,130,32,'Riapri',lambda:self.restart_pane(s,key),kind='soft')
  else:p.show((int(x+4),int(y+31),int(w-8),int(h-35)))
 def heading(self,x,y,w,h,t,ic,fn=None):
  self.card(x,y,w,h,'card');self.ico(x+18,y+17,ic,19);self.text(x+34,y+17,t,13,TEXT,True,width=w-58);self.line(x+9,y+33,x+w-9,y+33)
  if fn:
   tag=self.tag();self.text(x+w-16,y+17,'+',18,PURPLE,True,'center',tag);self.hit(tag,fn)
 def draw_right(self,x,y,w,h):
  # Layout follows the six cards of the reference. Compact heights retain all actions.
  gap=6;compact=h<770;heights=[133,105,106,119,108,116] if not compact else [113,79,79,88,79,92]
  available=h-gap*5;total=sum(heights);scale=min(1.0,available/total);heights=[max(56,int(v*scale)) for v in heights]
  if available>sum(heights):heights[-1]+=available-sum(heights)
  yy=y;rh=heights[0];self.heading(x,yy,w,rh,'Monitor risorse','monitor');step=max(15,(rh-36)//4)
  for i,(k,name,ic,col,color) in enumerate([('cpu','CPU','cpu','green','#8bea79'),('ram','RAM','ram','lilac','#d285ff'),('disk','Disco','disk','blue','#66c2ff'),('net','Rete','wifi','pink','#fc70c6')]):
   cy=yy+39+step*(i+.5);self.ico(x+20,cy,ic,18,col);self.text(x+37,cy,name,11,TEXT,True);obj=self.text(x+84,cy,'—',10,TEXT,False,width=w-157);self.metric_objects[k]=(obj,x+w-74,cy-7,x+w-12,cy+7,color);self.canvas.create_line(x+88,cy+step/2,x+w-9,cy+step/2,fill='#272440')
  yy+=rh+gap;rh=heights[1];self.heading(x,yy,w,rh,'SSH rapido','terminal',self.add_profile)
  self.render_items(x,yy,w,rh,self.cfg['profiles'],lambda p:(p.get('name','SSH'),p.get('user','')+' @ '+p.get('host','')),self.launch_ssh,'Configura il primo host SSH',self.add_profile,2)
  yy+=rh+gap;rh=heights[2];self.heading(x,yy,w,rh,'Attività','check',self.add_task)
  tasks=[t for t in self.cfg['tasks'] if isinstance(t,dict)];n=max(0,min(3,(rh-35)//21))
  if not tasks:self.empty_row(x,yy,w,'Aggiungi una nuova attività',self.add_task)
  for i,t in enumerate(tasks[:n]):
   cy=yy+45+i*21;tag=self.tag();self.card(x+10,cy-7,14,14,'active' if t.get('done') else 'soft',tag)
   if t.get('done'):self.ico(x+17,cy,'check',12,'white',tag)
   self.text(x+31,cy,t.get('text',''),11,MUTED if t.get('done') else TEXT,tag=tag,width=w-42);self.hit(tag,lambda t=t:self.toggle_task(t))
  yy+=rh+gap;rh=heights[3];self.heading(x,yy,w,rh,'Comandi recenti','clock',self.recent_dialog)
  recent=[p for p in self.cfg['recent'] if isinstance(p,dict)];self.render_items(x,yy,w,rh,recent,lambda p:(shlex.join(p.get('argv',[])),''),self.run_recent,'Avvia un comando dalla ricerca',self.palette,3,True)
  yy+=rh+gap;rh=heights[4];self.heading(x,yy,w,rh,'Snippet','code',self.add_snippet);self.render_items(x,yy,w,rh,self.cfg['snippets'],lambda p:(p.get('name','Snippet'),p.get('command','')),self.run_snippet,'Aggiungi uno snippet',self.add_snippet,2)
  yy+=rh+gap;rh=heights[5];self.heading(x,yy,w,rh,'Ambiente','disk');data=[('Shell',Path(self.cfg['shell']).name),('Host',platform.node()),('OS',state.os_name()),('Arch',platform.machine()),('Terminale','xterm · X11'),('Kernel',platform.release()),('CPU logiche',str(os.cpu_count() or '—')),('Uptime',state.uptime()),('Git','Installato' if shutil.which('git') else 'Non installato'),('Docker','Installato' if shutil.which('docker') else 'Non installato')]
  n=max(1,min(len(data),(rh-35)//17));step=min(23,(rh-35)//n)
  for i,(k,v) in enumerate(data[:n]):
   cy=yy+42+i*step;self.text(x+12,cy,k,11,MUTED);self.text(x+w-12,cy,v,11,TEXT,anchor='e',width=w-90);self.line(x+10,cy+step/2,x+w-10,cy+step/2,'#2a2441')
 def empty_row(self,x,y,w,t,fn):
  tag=self.tag();self.text(x+12,y+49,t,11,MUTED,tag=tag,width=w-35);self.text(x+w-14,y+49,'›',16,PURPLE,anchor='center',tag=tag);self.hit(tag,fn)
 def render_items(self,x,y,w,h,items,display,fn,empty,emptyfn,maxrows,mono=False):
  items=[p for p in items if isinstance(p,dict)];n=max(0,min(maxrows,(h-35)//(19 if mono else 30)))
  if not items:self.empty_row(x,y,w,empty,emptyfn);return
  for i,p in enumerate(items[:n]):
   a,b=display(p);step=19 if mono else 32;cy=y+44+i*step;tag=self.tag();self.ico(x+18,cy+3,'code' if mono else 'folder',14,tag=tag);self.text(x+32,cy,a,11,TEXT,not mono,tag=tag,width=w-62,mono=mono)
   if b:self.text(x+32,cy+13,b,10,MUTED,tag=tag,width=w-62)
   self.text(x+w-14,cy+3,'›',16,PURPLE,anchor='center',tag=tag);self.hit(tag,lambda p=p:fn(p))
 def draw_status(self,x,y,w,h):
  self.card(x,y,w,h,'bar');s=self.current();self.ico(x+19,y+h/2,'terminal',18,'green');self.text(x+35,y+h/2,'ROOT' if s and s.is_root else Path(self.cfg['shell']).name,11,'#ffb1df' if s and s.is_root else TEXT,True);tag=self.tag();self.ico(x+w-19,y+h/2,'panel',18,'white',tag);self.hit(tag,self.toggle_right)
  if w<1000:
   self.ico(x+110,y+h/2,'folder',18,'white');self.text(x+128,y+h/2,s.cwd if s else '—',11,TEXT,width=max(60,w-178));return
  self.text(x+102,y+h/2,platform.node()+' (locale)',11,TEXT,width=max(55,w*.18));xx=x+int(w*.27);self.ico(xx,y+h/2,'clock',17,'white');self.status_items['uptime']=self.text(xx+17,y+h/2,'Uptime: '+state.uptime(),11,TEXT,width=155);xx=x+int(w*.48);self.ico(xx,y+h/2,'folder',18,'white');self.text(xx+18,y+h/2,s.cwd if s else '—',11,TEXT,width=max(70,int(w*.22)));self.status_items['dot']=self.canvas.create_oval(x+w-169,y+h/2-3,x+w-163,y+h/2+3,fill='#c4aa7a',outline='');self.status_items['session']=self.text(x+w-151,y+h/2,'Sessione locale',11,MUTED,width=115);self.text(x+w-195,y+h/2,'UTF-8',11,MUTED,anchor='e')
 def open_monitor(self):
  if self.current_height<620:self.resource_dialog()
  else:self.toggle_aux()
 def toggle_right(self):
  if self.current_width<960 or self.current_height<650:self.resource_dialog();return
  self.show_right=not ((self.current_width>=1180) if self.show_right is None else self.show_right);self.request_draw()
 def resource_dialog(self):
  d,b=self.dialog('Monitor risorse',480,340);m=self.monitor.read()
  for name,value in [('CPU',pct(m['cpu'])),('RAM',pct(m['ram'])+'  '+m['mem']),('Disco',pct(m['disk'])+'  '+m['disk_text']),('Rete','—' if m['rx'] is None else '↓ '+state.size(m['rx'])+'/s   ↑ '+state.size(m['tx'])+'/s'),('Uptime',state.uptime())]:
   self.dlabel(b,name+'  ·  '+value).pack(fill='x',pady=7)
  self.dbtn(b,'Apri monitor processi',lambda:(d.destroy(),self.run_tool([shutil.which('htop') or 'top'],'Monitor',False)),True).pack(anchor='e',pady=12)
 def tick(self):
  if self.closing:return
  self.metrics=self.monitor.read();m=self.metrics
  for k in ('cpu','ram','disk'):
   if m[k] is not None:self.series[k].append(max(0,min(100,m[k])))
  if m['rx'] is not None:self.series['net'].append(m['rx']+m['tx'])
  s=self.current()
  if s:
   for p in s.all():
    if p.visible and not p.finished:p.fit()
  self.update_metrics();self.after(1500,self.tick)
 def update_metrics(self):
  c=self.canvas;m=self.metrics;vals={'cpu':pct(m['cpu']),'ram':pct(m['ram'])+'  '+m['mem'],'disk':pct(m['disk']),'net':'—' if m['rx'] is None else '↓ '+state.size(m['rx'])+' ↑ '+state.size(m['tx'])+'/s'};c.delete('sparkline')
  for k,(obj,x,y,x2,y2,color) in self.metric_objects.items():
   c.itemconfig(obj,text=self.trunc(vals[k],126,10));a=list(self.series[k]);c.create_rectangle(x,y,x2,y2,fill='#12162e',outline='',tags='sparkline')
   if len(a)>1:
    scale=max(100,max(a)) if k!='net' else max(1,max(a));p=[]
    for i,v in enumerate(a):p.extend((x+(x2-x)*i/(len(a)-1),y2-(y2-y-2)*v/scale))
    c.create_line(*p,fill=color,width=1.6,tags='sparkline')
  if 'uptime' in self.status_items:c.itemconfig(self.status_items['uptime'],text='Uptime: '+state.uptime())
  if 'session' in self.status_items:
   s=self.current();active=bool(s and s.main.proc and s.main.proc.poll() is None);c.itemconfig(self.status_items['dot'],fill=GREEN if active else '#c4aa7a');c.itemconfig(self.status_items['session'],text=('Scheda Root' if s.is_root else 'Terminale aperto') if active else 'Sessione terminata')
 def dialog(self,title,width=540,height=430):
  d=tk.Toplevel(self);d.title(title+' · Orion Shell');d.configure(bg='#15142d');d.transient(self);d.geometry(f'{width}x{height}+{max(0,self.winfo_rootx()+(self.winfo_width()-width)//2)}+{max(0,self.winfo_rooty()+(self.winfo_height()-height)//2)}');d.minsize(min(width,380),min(height,240));d.grab_set();d.focus_set();body=tk.Frame(d,bg='#15142d');body.pack(fill='both',expand=True,padx=18,pady=16);tk.Label(body,text=title,bg='#15142d',fg=TEXT,font=('DejaVu Sans',16,'bold')).pack(anchor='w',pady=(0,12));return d,body
 def dbtn(self,p,t,fn,primary=False):
  return tk.Button(p,text=t,command=fn,bg='#703bb4' if primary else '#30264d',fg=TEXT,activebackground='#8f58ce',activeforeground='white',relief='flat',bd=0,padx=12,pady=8,cursor='hand2',font=('DejaVu Sans',10))
 def dlabel(self,p,t):return tk.Label(p,text=t,bg='#15142d',fg=MUTED,font=('DejaVu Sans',10),anchor='w',justify='left',wraplength=495)
 def entry(self,p,text='',secret=False):
  e=tk.Entry(p,bg='#0c1026',fg=TEXT,insertbackground='white',selectbackground='#7041ac',relief='flat',highlightbackground='#57427d',highlightcolor='#ae7af7',highlightthickness=1,font=('DejaVu Sans',11),show='•' if secret else '');e.insert(0,str(text));return e
 def editor(self,title,fields,callback):
  d,b=self.dialog(title,500,max(220,125+len(fields)*61));entries=[]
  for name,value in fields:
   self.dlabel(b,name).pack(fill='x',pady=(3,4));e=self.entry(b,value);e.pack(fill='x',ipady=6,pady=(0,5));entries.append(e)
  def ok():
   try:callback([e.get().strip() for e in entries])
   except (ValueError,OSError) as exc:messagebox.showwarning(title,str(exc),parent=d);return
   d.destroy()
  self.dbtn(b,'Salva',ok,True).pack(anchor='e',pady=8);entries[0].focus_set();d.bind('<Return>',lambda e:ok());d.bind('<Escape>',lambda e:d.destroy())
 def list_dialog(self,title,items,describe,activate,add=None,remove=None,edit=None):
  d,b=self.dialog(title);self.dlabel(b,'Seleziona una voce per aprirla.').pack(fill='x',pady=(0,8));lb=tk.Listbox(b,bg='#10132b',fg=TEXT,selectbackground='#623b9d',selectforeground='white',relief='flat',highlightthickness=1,highlightbackground='#4b3b73',font=('DejaVu Sans',11),activestyle='none',exportselection=False);lb.pack(fill='both',expand=True)
  for p in items:lb.insert('end',describe(p))
  def selected():return items[lb.curselection()[0]] if lb.curselection() else None
  def action(fn):
   p=selected()
   if p is None:return
   d.destroy();fn(p)
  row=tk.Frame(b,bg='#15142d');row.pack(fill='x',pady=(12,0));self.dbtn(row,'Apri',lambda:action(activate),True).pack(side='left')
  for t,fn in [('Aggiungi',add),('Modifica',edit),('Rimuovi',remove)]:
   if fn:self.dbtn(row,t,(lambda fn=fn:(d.destroy(),fn())) if t=='Aggiungi' else (lambda fn=fn:action(fn))).pack(side='left',padx=5)
  self.dbtn(row,'Chiudi',d.destroy).pack(side='right');lb.bind('<Double-Button-1>',lambda e:action(activate));d.bind('<Escape>',lambda e:d.destroy())
 def sessions_dialog(self):self.list_dialog('Sessioni',list(enumerate(self.sessions)),lambda p:p[1].title+'  ·  '+p[1].cwd,lambda p:self.select_tab(p[0]),self.new_local,lambda p:self.close_tab(p[0]))
 def profiles_dialog(self):self.list_dialog('Profili SSH',[p for p in self.cfg['profiles'] if isinstance(p,dict)],lambda p:p.get('name','SSH')+'  ·  '+p.get('user','')+'@'+p.get('host',''),self.launch_ssh,self.add_profile,lambda p:self.remove_item('profiles',p),self.edit_profile)
 def add_profile(self):self.edit_profile(None)
 def edit_profile(self,p):
  old=p or {};fields=[('Nome del profilo',old.get('name','')),('Utente SSH',old.get('user',os.environ.get('USER',''))),('Host / indirizzo IP',old.get('host','')),('Porta',old.get('port','22'))]
  def done(v):
   name,user,host,port=v;state.ssh_args(user,host,port);obj={'name':name or host,'user':user,'host':host,'port':str(int(port))}
   if p:p.update(obj)
   else:self.cfg['profiles'].append(obj)
   self.persist();self.request_draw()
  self.editor('Profilo SSH',fields,done)
 def remove_item(self,key,p):
  if p in self.cfg[key] and messagebox.askyesno('Rimuovi','Rimuovere questa voce?',parent=self):self.cfg[key].remove(p);self.persist();self.request_draw()
 def add_task(self):
  def done(v):
   if not v[0]:raise ValueError('Inserisci il testo dell’attività.')
   self.cfg['tasks'].append({'text':v[0][:220],'done':False});self.persist();self.request_draw()
  self.editor('Nuova attività',[('Attività','')],done)
 def toggle_task(self,t):t['done']=not t.get('done');self.persist();self.request_draw()
 def add_snippet(self):self.edit_snippet(None)
 def edit_snippet(self,p):
  old=p or {}
  def done(v):
   name,cmd=v;command_args(cmd);obj={'name':name or cmd[:25],'command':cmd}
   if p:p.update(obj)
   else:self.cfg['snippets'].append(obj)
   self.persist();self.request_draw()
  self.editor('Snippet comando',[('Nome',old.get('name','')),('Comando e argomenti (senza pipe implicite)',old.get('command',''))],done)
 def snippets_dialog(self):self.list_dialog('Preferiti e snippet',[p for p in self.cfg['snippets'] if isinstance(p,dict)],lambda p:p.get('name','')+'  ·  '+p.get('command',''),self.run_snippet,self.add_snippet,lambda p:self.remove_item('snippets',p),self.edit_snippet)
 def run_snippet(self,p):
  try:
   a=command_args(p['command'])
   if messagebox.askyesno('Esegui snippet','Eseguire in una nuova sessione?\n'+p['command'],parent=self):self.run_tool(a,p.get('name','Snippet'))
  except (ValueError,KeyError) as e:messagebox.showwarning('Snippet',str(e),parent=self)
 def run_recent(self,p):
  a=p.get('argv',[])
  if not a or not isinstance(a,list) or not all(isinstance(s,str) for s in a):return
  if messagebox.askyesno('Ripeti comando',shlex.join(a)+'\n\nEseguire in una nuova sessione?',parent=self):self.add_session(p.get('title','Comando'),a,p.get('cwd'),True,remember=True)
 def recent_dialog(self):self.list_dialog('Comandi recenti della GUI',[p for p in self.cfg['recent'] if isinstance(p,dict)],lambda p:shlex.join(p.get('argv',[])),self.run_recent,remove=lambda p:self.remove_item('recent',p))
 def palette(self):
  d,b=self.dialog('Ricerca e comandi',560,420);self.dlabel(b,'Cerca una sessione, un’azione o un comando. I comandi vengono aperti solo su conferma.').pack(fill='x');e=self.entry(b);e.pack(fill='x',ipady=8,pady=10);lb=tk.Listbox(b,bg='#10132b',fg=TEXT,selectbackground='#623b9d',highlightthickness=0,relief='flat',font=('DejaVu Sans',11));lb.pack(fill='both',expand=True);matches=[]
  actions=[('Nuova sessione',self.new_local),('Accesso Root',self.new_root),('SSH rapido',self.profiles_dialog),('Split view',self.split_view),('Esegui script',self.run_script),('Git status',lambda:self.run_tool(['git','status'],'Git')),('Docker ps',lambda:self.run_tool(['docker','ps'],'Docker')),('Log di sistema',lambda:self.run_tool(['journalctl','-f','-n','40'],'Log')),('Monitor risorse',self.toggle_aux),('Impostazioni',self.settings),('Copia dal terminale',lambda:self.terminal_action(self.active_pane(),'copy')),('Incolla nel terminale',lambda:self.terminal_action(self.active_pane(),'paste')),('Cerca nello storico',lambda:self.capture(self.active_pane())),('Modalità concentrata',self.toggle_focus_mode),('Schermo intero',self.toggle_fullscreen),('Preferiti e snippet',self.snippets_dialog),('Apri cartella di lavoro',self.choose_cwd)]
  actions += [('Sessione: '+s.title,lambda i=i:self.select_tab(i)) for i,s in enumerate(self.sessions)]
  actions += [('Recente: '+shlex.join(p.get('argv',[])),lambda p=p:self.run_recent(p)) for p in self.cfg['recent'] if isinstance(p,dict)]
  def filter_items(_=None):
   matches[:]=[(t,f) for t,f in actions if e.get().casefold() in t.casefold()];lb.delete(0,'end')
   for t,_ in matches:lb.insert('end',t)
  def pick(_=None):
   if lb.curselection():fn=matches[lb.curselection()[0]][1];d.destroy();fn()
  def run():
   try:a=command_args(e.get())
   except ValueError as ex:messagebox.showwarning('Comando',str(ex),parent=d);return
   d.destroy();self.run_tool(a,Path(a[0]).name)
  row=tk.Frame(b,bg='#15142d');row.pack(fill='x',pady=(12,0));self.dbtn(row,'Apri selezione',pick,True).pack(side='left');self.dbtn(row,'Esegui comando',run).pack(side='right');e.bind('<KeyRelease>',filter_items);e.bind('<Return>',lambda ev:run());lb.bind('<Double-Button-1>',pick);filter_items();e.focus_set()
 def choose_cwd(self):
  p=filedialog.askdirectory(parent=self,initialdir=self.current().cwd if self.current() else str(Path.home()))
  if p:self.add_session(Path(p).name or '/',self.local_argv(),p)
 def notifications(self):
  d,b=self.dialog('Notifiche',480,270);self.dlabel(b,self.notice_text or 'Nessuna notifica generata da Orion Shell.').pack(fill='x');self.dbtn(b,'Chiudi',d.destroy).pack(anchor='e',pady=20)
 def settings(self):
  d,b=self.dialog('Impostazioni terminale',550,550);self.dlabel(b,'Shell di login (percorso eseguibile)').pack(fill='x');shell=self.entry(b,self.cfg['shell']);shell.pack(fill='x',ipady=6,pady=7);self.dlabel(b,'Dimensione caratteri (8–24 pt)').pack(fill='x');fs=self.entry(b,self.cfg['font']);fs.pack(fill='x',ipady=6,pady=7);v1=tk.BooleanVar(value=self.cfg['welcome']);v2=tk.BooleanVar(value=self.cfg['aux'])
  for t,v in [('Mostra informazioni reali all’apertura',v1),('Apri monitor e log nella sessione iniziale',v2)]:tk.Checkbutton(b,text=t,variable=v,bg='#15142d',fg=TEXT,activebackground='#15142d',activeforeground=TEXT,selectcolor='#40305e',font=('DejaVu Sans',10),anchor='w').pack(fill='x',pady=6)
  cv=tk.BooleanVar(value=self.cfg['ctrl_v']);ctx=tk.BooleanVar(value=self.cfg['context_menu']);confirm=tk.BooleanVar(value=self.cfg['confirm_close'])
  for t,v in [('Ctrl+V incolla (disabilita il comando letterale della shell)',cv),('Menu contestuale con tasto destro (altrimenti Shift+destro)',ctx),('Conferma prima di chiudere una sessione',confirm)]:tk.Checkbutton(b,text=t,variable=v,bg='#15142d',fg=TEXT,activebackground='#15142d',activeforeground=TEXT,selectcolor='#40305e',font=('DejaVu Sans',10),anchor='w').pack(fill='x',pady=4)
  self.dlabel(b,'Righe di cronologia (1.000–100.000)').pack(fill='x');sb=self.entry(b,self.cfg['scrollback']);sb.pack(fill='x',ipady=5,pady=5)
  self.dlabel(b,'Le preferenze del motore si applicano ai nuovi terminali. Ctrl+C resta il segnale di interruzione.').pack(fill='x',pady=6)
  def ok():
   try:
    path=shell.get().strip();size=int(fs.get());lines=int(sb.get());
    if not 1000<=lines<=100000:raise ValueError('Cronologia fuori intervallo.')
    if not os.path.isabs(path) or not os.path.isfile(path) or not os.access(path,os.X_OK) or not 8<=size<=24:raise ValueError('Shell o dimensione non valida.')
   except ValueError as e:messagebox.showwarning('Impostazioni',str(e),parent=d);return
   self.cfg.update(shell=path,font=size,welcome=v1.get(),aux=v2.get(),ctrl_v=cv.get(),context_menu=ctx.get(),confirm_close=confirm.get(),scrollback=lines);self.persist();d.destroy();self.request_draw()
  if horizon:self.dbtn(b,horizon.title(),lambda:horizon.open_account()).pack(anchor='w',pady=4)
  self.dbtn(b,'Salva',ok,True).pack(anchor='e')

def parse(argv=None):
 ap=argparse.ArgumentParser(description='Orion Shell — terminale X11');ap.add_argument('--working-directory','--workdir',dest='working_directory');ap.add_argument('-T','--title');ap.add_argument('--hold','--noclose','-hold',action='store_true');ap.add_argument('--no-aux',action='store_true');ap.add_argument('--root',action='store_true',help='Apri una scheda con autenticazione Root grafica');ap.add_argument('--geometry');ap.add_argument('--fullscreen',action='store_true');ap.add_argument('--smoke-test',action='store_true');ap.add_argument('--diagnose',action='store_true');ap.add_argument('--version',action='version',version='Orion Shell 1.3.4');ap.add_argument('-e','--execute',nargs=argparse.REMAINDER);ap.add_argument('--command',dest='command_string');ap.add_argument('command',nargs='*');a=ap.parse_args(argv)
 if a.command_string:
  if a.execute or a.command:ap.error('Specifica un solo comando.')
  try:a.execute=command_args(a.command_string)
  except ValueError as ex:ap.error(str(ex))
 if not a.execute and a.command:a.execute=a.command
 if a.root and a.execute:ap.error('--root non può essere combinato con un comando da eseguire.')
 if a.execute and len(a.execute)==1 and not Path(a.execute[0]).exists() and not shutil.which(a.execute[0]) and any(c.isspace() for c in a.execute[0]):
  try:a.execute=command_args(a.execute[0])
  except ValueError as ex:ap.error(str(ex))
 return a

def main():
 args=parse()
 if args.diagnose:
  cfg=state.load();print('Orion Shell 1.3.4\nDISPLAY:',os.environ.get('DISPLAY','non impostato'),'\nMotore:',shutil.which('xterm') or 'assente','\nShell:',cfg['shell'],'\nTerminale di sistema:',os.path.realpath('/usr/bin/x-terminal-emulator'),'\nTk:',tk.TkVersion,'\nConfigurazione:',state.STATE,'\nCtrl+V:',cfg['ctrl_v'],'\nCronologia:',cfg['scrollback']);return
 app=Shell(args)
 if args.fullscreen:app.attributes('-fullscreen',True);app.bind('<Escape>',lambda e:app.attributes('-fullscreen',False))
 if args.smoke_test:app.after(4000,lambda:app.on_close(False))
 def terminate(*_):app.after(0,lambda:app.on_close(False))
 signal.signal(signal.SIGTERM,terminate);signal.signal(signal.SIGINT,terminate)
 app.mainloop()
if __name__=='__main__':
 try:main()
 except Exception:
  import traceback
  detail=traceback.format_exc();sys.stderr.write(detail)
  try:
   directory=Path(os.environ.get('XDG_STATE_HOME',Path.home()/'.local/state'))/'orion-shell';directory.mkdir(parents=True,exist_ok=True,mode=0o700);log=directory/'startup-error.log'
   fd=os.open(log,os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600)
   with os.fdopen(fd,'w') as f:f.write(detail)
   r=tk._default_root or tk.Tk();r.withdraw();messagebox.showerror('Orion Shell','Impossibile avviare Orion Shell.\nDettagli: '+str(log),parent=r);r.destroy()
  except Exception:pass
  sys.exit(1)
