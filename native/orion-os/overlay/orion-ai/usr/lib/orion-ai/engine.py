"""Orion AI. Keep the system dispatcher and the chat boundary separate."""
import os, re, subprocess, shutil, urllib.request, urllib.error, json, stat, base64, io, wave
from pathlib import Path
from gi.repository import Gio
ENDPOINT="https://orionai-interface.dev-ryzn.workers.dev/api/"
MODELS={"Flash":"fast","Advance":"smart","Pime":"advance","Magicants":"mostro","Infinity":"infinity"}
APPS=[
 ("FileHub Pro","folder-open","filehub-pro",("file","filehub","gestore file")),
 ("Orion Shell","terminal","orion-shell",("shell","terminale","terminal")),
 ("Orion DocSuite","file-text","orion-doc",("docsuite","doc","documenti","orion doc")),
 ("Calendario","calendar-days","orion-calendar",("calendario","agenda")),
 ("Meteo","cloud-sun","orion-meteo",("meteo",)),
 ("Impostazioni","settings","orion-settings",("impostazioni","preferenze")),
 ("OrionWeb","app-window","orionweb",("browser","internet","orion web")),
 ("Aura Music","audio-lines","aura-music",("musica","aura music")),
 ("Horizon Store","layout-grid","horizon-store",("store",))]
def norm(s):return ' '.join(s.lower().strip(' .?!').split())
def catalog():
    found=[]
    for label,ico,exe,aliases in APPS:
        if os.access('/usr/bin/'+exe,os.X_OK):
            found.append((label,ico,exe,aliases,None))
    for app in Gio.AppInfo.get_all():
        try:
            label=app.get_display_name()
            ident=app.get_id()
            if not label or not ident or not app.should_show() or ident=='orion-ai.desktop':continue
            if any(norm(t[0])==norm(label) or t[2]+'.desktop'==ident for t in found):continue
            if not shutil.which(app.get_executable()):continue
            found.append((label,'app-window',ident,(),app))
        except Exception:continue
    index={r[2]+'.desktop':(i,r) for i,r in enumerate(APPS)}
    for j,item in enumerate(found):
        if item[2] in index:
            _,entry=index[item[2]]
            found[j]=(entry[0],entry[1],item[2],entry[3],item[4])
    def rank(item):return index.get(item[2] if item[4] else item[2]+'.desktop',(99,))[0]
    return sorted(found,key=lambda v:(rank(v),v[0].lower()))
def execute(app):
    label,_,exe,_,entry=app
    if entry:
        if not entry.launch([],None):raise ValueError("Avvio non riuscito.")
    else:
        if exe not in [r[2] for r in APPS]:raise ValueError('App non disponibile.')
        subprocess.Popen(['/usr/bin/'+exe],start_new_session=True)
def command(text,items):
    t=norm(text)
    if t in ('app','app di sistema','mostra app','mostra le app','apri app'):return 'list',None
    m=re.fullmatch(r"(?:apri|avvia|lancia|mostra|open) (?:(?:il |la |le |l[’\x27]|l[’\x27]app ))?(.+)",t)
    if m:
        name=m.group(1)
        for app in items:
            if name in (norm(app[0]),*app[3]):return 'app',app
        return 'find',name
    m=re.fullmatch(r"(?:(?:imposta|metti|regola) (?:il )?)?volume (?:al )?(\d{1,3})(?:%| per cento)?",t)
    if m and int(m[1])<=100:return 'control',('Volume al '+m[1]+'%', ['/usr/bin/pactl','set-sink-volume','@DEFAULT_SINK@',m[1]+'%'])
    if t in ('silenzia','disattiva audio','riattiva audio'):
        return 'control',('Audio riattivato' if t=='riattiva audio' else 'Audio disattivato',['/usr/bin/pactl','set-sink-mute','@DEFAULT_SINK@','0' if t=='riattiva audio' else '1'])
    tracks={'pausa':'pause','metti in pausa':'pause','riprendi':'play','brano successivo':'next','brano precedente':'previous'}
    if t in tracks:return 'control',(t.capitalize(),['/usr/bin/playerctl',tracks[t]])
    return None,None
def file_text(paths):
    data=[]
    for p in paths[:6]:
        f=Path(p)
        if not f.is_absolute() or f.is_symlink():raise ValueError('Seleziona un file locale o una cartella, senza collegamenti.')
        if any(part in {'.ssh','.gnupg','.aws','.config','proc','sys','dev'} for part in f.parts) or f.name.startswith('.env') or f.suffix.lower() in ('.key','.pem','.kdbx','.p12'):raise ValueError('Percorso riservato. Seleziona un altro file.')
        kind=f.stat().st_mode
        if stat.S_ISDIR(kind):
            from itertools import islice
            data.append(f.name+" · fino a 80 nomi\n"+'\n'.join(sorted(islice((p.name for p in f.iterdir() if not p.name.startswith('.')),80))))
        elif stat.S_ISREG(kind):
            if f.suffix.lower() in ('.pdf','.odoc'):
                import pymupdf as pdf
                if f.stat().st_size>16*1024*1024:raise ValueError('Apri il PDF in DocSuite e scegli una pagina.')
                with pdf.open(f) as doc:
                    if doc.needs_pass or not (doc.permissions & pdf.PDF_PERM_COPY):raise ValueError('Questo documento protegge il testo.')
                    chunk='\n'.join(doc[i].get_text()[:8000] for i in range(min(5,len(doc))))
            elif f.suffix.lower() in ('.txt','.log','.csv','.json','.md','.html','.py','.sh','.js','.css','.xml','.yaml','.yml','.ts','.rs','.ini','.toml','.c','.cpp','.java','.kt','.swift','.tex','.sql'):
                with f.open('r',encoding='utf-8-sig',errors='replace') as stream:chunk=stream.read(16001)
                if '\0' in chunk:raise ValueError("Il file non è in formato testo.")
            else:chunk='Formato '+(f.suffix[1:].upper() or 'file')+' · '+str(f.stat().st_size)+' byte. Solo metadati.'
            data.append(f.name+'\n'+chunk)
        else:raise ValueError('Formato non supportato.')
    return '\n\n'.join(data)[:16000]
def post(path,payload):
    req=urllib.request.Request(ENDPOINT+path,data=json.dumps(payload,ensure_ascii=False).encode(),headers={'Content-Type':'application/json','User-Agent':'OrionNative/0.2.2'})
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*args,**kwargs):return None
    try:
        with urllib.request.build_opener(NoRedirect).open(req,timeout=210) as response:
            result=json.loads(response.read(1500000))
            if result.get("text"):return result["text"].strip()
            raise ValueError('Nessuna risposta disponibile. Riprova.')
    except urllib.error.HTTPError as error:
        if error.code==429:raise ValueError('Limite raggiunto. Controlla il piano sul sito o riprova più tardi.')
        raise ValueError('Orion AI non disponibile · HTTP '+str(error.code))
    except (OSError,TimeoutError):raise ValueError('Connessione non disponibile. Puoi usare i comandi locali.')
def ask(model,history,voice=False):
    budget=31000
    rows=[]
    for sender,text in history[-60:][::-1]:
        if len(text)>budget:break
        budget-=len(text)
        rows.insert(0,dict(sender=sender,text=text))
    if not rows:raise ValueError('Riduci la lunghezza del testo.')
    return post('generate',dict(key=MODELS[model],language='it',mode='chat',history=rows,voice=voice))
