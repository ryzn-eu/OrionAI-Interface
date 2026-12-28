#!/usr/bin/python3
import os, subprocess, sys, json, time
from pathlib import Path
from logging.handlers import RotatingFileHandler
import logging
from gi.repository import Gio, GLib
from reveal import local_path, reveal_groups
NAME='org.freedesktop.FileManager1'
OBJ='/org/freedesktop/FileManager1'
DIAG='org.horizon.FileHub.Reveal'
VERSION='1.0.14'
log=logging.getLogger('filehub-reveal'); log.setLevel(logging.INFO)
def setup_log():
    d=Path(os.environ.get('XDG_STATE_HOME') or Path.home()/'.local/state')/'filehub-pro'
    d.mkdir(mode=0o700,parents=True,exist_ok=True)
    f=d/'reveal.log'
    fd=os.open(f,os.O_WRONLY|os.O_CREAT|os.O_APPEND|os.O_NOFOLLOW,0o600);os.close(fd);f.chmod(0o600)
    h=RotatingFileHandler(f,maxBytes=256*1024,backupCount=1);h.setFormatter(logging.Formatter('%(asctime)s %(message)s'));log.addHandler(h)
def diagnostic(conn,sender,path,iface,method,params,inv):
    inv.return_value(GLib.Variant('(s)',(VERSION,)))
XML='<node><interface name="'+NAME+'">'+''.join('<method name="'+m+'"><arg type="as" direction="in"/><arg type="s" direction="in"/></method>' for m in ('ShowItems','ShowFolders','ShowItemProperties'))+'</interface></node>'
def handle(conn,sender,path,iface,method,params,inv):
    try:
        uris,startup=params.unpack()
        log.info('%s %s',method,json.dumps(uris,ensure_ascii=True))
        if method=='ShowItemProperties':
            inv.return_dbus_error(NAME+'.NotSupported','Properties dialog not implemented');return
        if method=='ShowItems':
            commands=[['--reveal','--',*targets] for targets in reveal_groups(uris).values()]
        else:
            commands=[['--',str(local_path(uri))] if local_path(uri).is_dir() else ['--reveal','--',str(local_path(uri))] for uri in uris]
        for args in commands:
            env=os.environ.copy()
            if startup: env['DESKTOP_STARTUP_ID']=startup
            # The exact file arguments are preserved end-to-end.
            proc=subprocess.Popen(['/usr/bin/filehub-pro',*args],env=env,start_new_session=True,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            log.info('launch pid=%s args=%s',proc.pid,json.dumps(args,ensure_ascii=True))
        inv.return_value(None)
    except Exception as e:
        log.exception('Reveal request failed'); inv.return_dbus_error(NAME+'.Error',str(e))
def main():
    if os.getuid()==0: sys.exit('Run as desktop user')
    setup_log()
    bus=Gio.bus_get_sync(Gio.BusType.SESSION,None)
    info=Gio.DBusNodeInfo.new_for_xml(XML)
    bus.register_object(OBJ,info.interfaces[0],handle,None,None)
    diag=Gio.DBusNodeInfo.new_for_xml('<node><interface name="'+DIAG+'"><method name="Version"><arg type="s" direction="out"/></method></interface></node>')
    bus.register_object(OBJ,diag.interfaces[0],diagnostic,None,None)
    result=bus.call_sync('org.freedesktop.DBus','/org/freedesktop/DBus','org.freedesktop.DBus','RequestName',GLib.Variant('(su)',(NAME,6)),GLib.VariantType.new('(u)'),Gio.DBusCallFlags.NONE,5000,None).unpack()[0]
    if result not in (1,4): sys.exit('FileManager1 already owned')
    log.info('FileManager1 active version=%s pid=%s',VERSION,os.getpid())
    GLib.MainLoop().run()
if __name__=='__main__':main()
