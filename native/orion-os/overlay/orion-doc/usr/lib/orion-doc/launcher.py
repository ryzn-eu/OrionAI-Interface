"""Start the suite with diagnostic capture, even if Qt aborts before creating a window."""
import os,sys,subprocess,tempfile,time,shutil
from pathlib import Path

def main():
    root=Path(__file__).resolve().parent
    folder=Path(os.environ.get('XDG_STATE_HOME') or Path.home()/'.local/state')/'orion-docsuite'
    logfile=None
    def fail(message):
        print(message,file=sys.stderr,flush=True)
        if os.environ.get('DISPLAY') and shutil.which('xmessage'):
            try:subprocess.Popen(['/usr/bin/xmessage','-center','-buttons','Chiudi:0','-title','Orion DocSuite — Errore di avvio',message],start_new_session=True)
            except OSError:pass
    if os.geteuid()==0:
        fail('Orion DocSuite deve essere avviato come utente normale, non con sudo.');return 1
    try:
        folder.mkdir(parents=True,exist_ok=True,mode=0o700)
        fd,name=tempfile.mkstemp(prefix='startup-',suffix='.log',dir=folder);logfile=Path(name)
        env=os.environ.copy()
        # Do not let another app's bundled Qt plugin paths contaminate Debian Qt.
        for key in ('QT_PLUGIN_PATH','QT_QPA_PLATFORM_PLUGIN_PATH'):env.pop(key,None)
        with os.fdopen(fd,'wb') as log:
            log.write(('Orion DocSuite 1.0.6 · '+time.strftime('%Y-%m-%d %H:%M:%S')+'\n').encode());log.flush()
            result=subprocess.run([sys.executable,'-E','-s','-u','-X','faulthandler',str(root/'office.py'),*sys.argv[1:]],stdout=log,stderr=subprocess.STDOUT,env=env)
        final=folder/'startup.log';os.replace(logfile,final);logfile=None
        if '--diagnose' in sys.argv or result.returncode:
            with final.open('rb') as f:f.seek(max(0,final.stat().st_size-12000));tail=f.read().decode('utf-8','replace')
            if result.returncode:fail('Avvio non riuscito (codice '+str(result.returncode)+').\n\n'+tail[-1800:]+'\n\nRegistro completo: '+str(final))
            else:print(tail,end='')
        return result.returncode if result.returncode>=0 else 128-result.returncode
    except Exception as e:
        fail('Orion DocSuite: '+str(e)+'\nRegistro: '+str(logfile or folder/'startup.log'));return 1
    finally:
        if logfile and logfile.exists():
            try:os.replace(logfile,folder/'startup.log')
            except OSError:pass
if __name__=='__main__':raise SystemExit(main())
