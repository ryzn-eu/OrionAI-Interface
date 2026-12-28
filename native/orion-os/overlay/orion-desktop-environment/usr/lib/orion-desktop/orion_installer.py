#!/usr/bin/env python3
"""Orion application setup wizard. APT remains the package transaction engine."""
from i18n import tr
import os,sys,tempfile,concurrent.futures,shutil,subprocess,re
from pathlib import Path
from setup_ui import *
import orion_qt_dialogs as dialogs
from installer_core import stage_package,installed_version,native_architectures
from desktop_surface import desktop_directory
import android_core as android
import windows_core as windows
import neutron_install
import json

WIZARD_QSS=SETUP_QSS+'''
QWidget#setupRoot {background:#0b0d22;} QFrame#card {background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #181a38,stop:1 #101328);border-color:#302955;}
QLabel#heading {font-size:30px;font-weight:750;} QLabel#heroText {font-size:21px;color:#d4cbf4;} QLabel#badge {background:#252044;border:1px solid #62509a;border-radius:14px;padding:7px 12px;color:#e4d7ff;}
QFrame#feature {background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #2c2056,stop:1 #171a39);border:1px solid #544278;border-radius:13px;}
QFrame#footer {background:#12152b;border:1px solid #302953;border-radius:16px;} QLineEdit {background:#1e2040;border:1px solid #65518f;border-radius:9px;color:#f2ecff;}
QCheckBox::indicator {width:18px;height:18px;border:1px solid #8071ac;border-radius:5px;background:#1a1933;} QCheckBox::indicator:checked {background:#a448ef;image:url(ASSET/check-setup.png);border-color:#d19aff;} QCheckBox:disabled {color:#8f88a7;}
QPushButton#primary {padding:12px 27px;} QPushButton#nav {font-size:13px;min-height:24px;} QProgressBar::chunk {background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #8045e7,stop:1 #e26bff);}
'''.replace('ASSET',str(A))

def feature(symbol,title,subtitle):
    f,l=frame('feature',10);r=W.QHBoxLayout();ic=label(symbol);ic.setStyleSheet('font-size:26px;color:#d78dff;background:#352052;border:1px solid #8154af;border-radius:12px;');ic.setAlignment(ALIGN.AlignCenter);ic.setFixedSize(48,48);r.addWidget(ic);v=W.QVBoxLayout();v.setSpacing(3);v.addWidget(label(title,'section',True));v.addWidget(label(subtitle,'muted',True));r.addLayout(v,1);l.addLayout(r);return f

def installed_launchers(package):
    """Only use desktop entries actually owned by the freshly installed package."""
    r=subprocess.run(['/usr/bin/dpkg-query','-L',package],capture_output=True,text=True,timeout=10)
    if r.returncode:return []
    import configparser
    result=[]
    for line in r.stdout.splitlines():
        p=Path(line)
        if p.parent!=Path('/usr/share/applications') or p.suffix!='.desktop' or not p.is_file():continue
        c=configparser.ConfigParser(interpolation=None,strict=False);c.optionxform=str
        try:
            c.read(p,encoding='utf-8');v=c['Desktop Entry']
            if v.get('Type')=='Application' and v.get('Exec') and v.get('NoDisplay','').lower()!='true' and v.get('Hidden','').lower()!='true':result.append(p)
        except (OSError,ValueError,configparser.Error,KeyError):continue
    return result

def create_shortcuts(package,desktop,autostart,apk=False,win=False):
    entries=[windows.apps()/(package+'.desktop')] if win else android.installed_launchers(package) if apk else installed_launchers(package)
    if not entries:return 'Nessun collegamento applicazione dichiarato dal pacchetto.'
    warnings=[]
    for src in entries:
        for directory in ([desktop_directory()] if desktop else [])+([Path(os.environ.get('XDG_CONFIG_HOME',Path.home()/'.config'))/'autostart'] if autostart else []):
            try:
                directory.mkdir(parents=True,exist_ok=True);target=directory/src.name
                with src.open('rb') as f,target.open('xb') as out:shutil.copyfileobj(f,out)
                target.chmod(0o755 if directory==desktop_directory() else 0o644)
            except FileExistsError:continue
            except OSError as e:warnings.append(str(e))
    return ' · '.join(warnings)

class Installer(W.QMainWindow):
    def __init__(self,path=None):
        super().__init__();self.setWindowTitle('Orion Installer — Installazione applicazione');self.setMinimumSize(720,460);self.resize(1360,790);self.stage=None;self.job=None;self.active=False;self.ready=False;self.success=False;self.pool=concurrent.futures.ThreadPoolExecutor(max_workers=1);self.timer=C.QTimer(self);self.timer.timeout.connect(self.poll);self.timer.start(80);self.setStyleSheet(WIZARD_QSS);self.index=0;self.is_apk=False;self.is_win=False;self.win_choice=0;self.win_id=None;self.win_output=""
        root=W.QWidget();root.setObjectName('setupRoot');self.setCentralWidget(root);outer=W.QVBoxLayout(root);outer.setContentsMargins(8,8,8,8);outer.setSpacing(9)
        top=header('Installazione applicazione');outer.addWidget(top)
        main=W.QHBoxLayout();main.setSpacing(10);outer.addLayout(main,1)
        side,self.steps=sidebar(['Benvenuto','Licenza e dettagli','Opzioni di installazione','Installazione','Completato']);side.setMinimumWidth(198);side.setMaximumWidth(272);main.addWidget(side)
        scenic=side.findChild(Scenic)
        if scenic:scenic.photo=G.QPixmap(str(A/'setup-package-wave.jpg'))
        for b,mark in zip(self.steps,('⌂','▤','☷','◇','✓')):b.setText(mark+'    '+b.text().split('    ',1)[-1])
        right=W.QWidget();rl=W.QVBoxLayout(right);rl.setContentsMargins(0,0,0,0);rl.setSpacing(10);main.addWidget(right,1)
        hero=Scenic('setup-package-hero.jpg');hero.setMinimumHeight(145);hero.setMaximumHeight(174);hl=W.QHBoxLayout(hero);hl.setContentsMargins(18,13,16,13)
        self.fileicon=W.QLabel();self.fileicon.setFixedSize(100,100);self.fileicon.setPixmap(G.QPixmap(str(A/'installer.png')).scaled(94,94,C.Qt.AspectRatioMode.KeepAspectRatio,C.Qt.TransformationMode.SmoothTransformation));hl.addWidget(self.fileicon)
        text=W.QVBoxLayout();text.setSpacing(6);self.heroHeading=label('Benvenuto in Orion Installer','heading',True);text.addWidget(self.heroHeading);self.heroSubtitle=label('Installa e aggiorna le applicazioni per OrionOS.','heroText',True);text.addWidget(self.heroSubtitle);badges=W.QHBoxLayout();self.version=label('Versione —','badge');self.subtitle=label('Orion Executable (.oex)','badge');badges.addWidget(self.version);badges.addWidget(self.subtitle);badges.addStretch();text.addLayout(badges);text.addStretch();hl.addLayout(text,1);self.pick=button('Apri pacchetto',self.choose);hl.addWidget(self.pick,0,ALIGN.AlignTop);self.pickFolder=button('Importa cartella Windows',self.choose_folder);hl.addWidget(self.pickFolder,0,ALIGN.AlignTop);rl.addWidget(hero)
        self.pages=W.QStackedWidget();rl.addWidget(self.pages,1)
        def page():
            sc,l=scroll_body();sc.setHorizontalScrollBarPolicy(C.Qt.ScrollBarPolicy.ScrollBarAsNeeded);self.pages.addWidget(sc);return l
        v=page();welcome,wl=frame('card',16);wr=W.QHBoxLayout();wr.setSpacing(18);visual,vi=frame('hero',18);visual.setMinimumWidth(220);self.name=label('Seleziona un file','heading',True);vi.addWidget(label('ORION  /  SOFTWARE PACKAGE','eyebrow'));self.visualIcon=W.QLabel();self.visualIcon.setAlignment(ALIGN.AlignCenter);self.visualIcon.setMinimumHeight(106);self.visualIcon.setMaximumHeight(270);self.visualIcon.setPixmap(G.QPixmap(str(A/'oex.png')).scaled(96,96,C.Qt.AspectRatioMode.KeepAspectRatio,C.Qt.TransformationMode.SmoothTransformation));vi.addWidget(self.visualIcon);vi.addWidget(self.name);self.packageInfo=label('Apri un pacchetto OEX, DEB, APK, EXE o MSI per leggere i dati reali.','muted',True);vi.addWidget(self.packageInfo);vi.addStretch();wr.addWidget(visual,4)
        info=W.QVBoxLayout();info.addWidget(label('Installazione del software','heading',True));self.desc=W.QPlainTextEdit();self.desc.setReadOnly(True);self.desc.setMinimumHeight(88);self.desc.setMaximumHeight(125);self.desc.setPlainText('Apri un pacchetto per visualizzare la descrizione.');info.addWidget(self.desc);grid=W.QGridLayout();grid.setSpacing(8)
        for i,(ic,t,sub) in enumerate([('◇','Formato Orion','OEX, DEB, APK, EXE e MSI'),('✓','Verifica archivio','Metadati e SHA-256'),('⌁','Dipendenze','APT, Android o importazione Windows'),('▣','Autorizzazione','Privilegi solo su richiesta')]):grid.addWidget(feature(ic,t,sub),i//2,i%2)
        info.addLayout(grid);wr.addLayout(info,5);wl.addLayout(wr);v.addWidget(welcome);summary,sl=frame();self.check=label('In attesa di un file','muted',True);sl.addWidget(self.check);v.addWidget(summary);v.addStretch()
        v=page();details,dl=frame();dl.addWidget(label('Informazioni del pacchetto','heading'));self.fields={}
        for k,title in [('Version','Versione'),('Maintainer','Sviluppatore / manutentore dichiarato'),('Architecture','Architettura'),('Installed','Versione installata'),('Size','Dimensione archivio / installazione'),('Homepage','Sito dichiarato'),('SHA','SHA-256')]:
            row=W.QHBoxLayout();row.addWidget(label(title,'muted',True),1);val=label('—',wrap=True);val.setTextInteractionFlags(C.Qt.TextInteractionFlag.TextSelectableByMouse);row.addWidget(val,2);dl.addLayout(row);self.fields[k]=val
        v.addWidget(details);lic,ll=frame();ll.addWidget(label('Contratto di licenza / provenienza','section'));self.license=label('Nessuna licenza dichiarata nei metadati.','muted',True);ll.addWidget(self.license);ll.addWidget(label('Il nome dello sviluppatore è dichiarato dal pacchetto, non una firma verificata. L’installazione può eseguire codice amministrativo. Procedi soltanto se conosci la provenienza.','muted',True));v.addWidget(lic);v.addStretch()
        v=page();opt,ol=frame();ol.addWidget(label('Opzioni di installazione','heading'));ol.addWidget(label('Cartella di installazione','section'));self.dest=W.QLineEdit('Percorsi definiti dal pacchetto · radice del sistema /');self.dest.setReadOnly(True);ol.addWidget(self.dest);self.winSelect=W.QComboBox();self.winSelect.hide();ol.addWidget(self.winSelect);ol.addWidget(label('I pacchetti definiscono i propri percorsi. Gli APK vengono installati nel runtime Android.','muted',True));self.disk=label('—','muted',True);ol.addWidget(self.disk);self.desktopOpt=W.QCheckBox('Crea scorciatoie sul desktop (se disponibili)');self.startOpt=W.QCheckBox('Avvia al login (solo applicazioni dichiarate nel pacchetto)');ol.addWidget(label('Le voci del menu applicazioni vengono registrate dal pacchetto.','muted',True));ol.addWidget(self.desktopOpt);ol.addWidget(self.startOpt);v.addWidget(opt);dep,dd=frame();dd.addWidget(label('Dipendenze dichiarate','section'));self.deps=W.QPlainTextEdit();self.deps.setReadOnly(True);self.deps.setMinimumHeight(110);dd.addWidget(self.deps);v.addWidget(dep);v.addStretch()
        v=page();progress,pl=frame();pl.addWidget(label('Installazione in corso','heading'));self.phase=label('In attesa di conferma.','muted',True);pl.addWidget(self.phase);self.progress=W.QProgressBar();self.progress.setRange(0,0);self.progress.hide();pl.addWidget(self.progress);self.log=W.QPlainTextEdit();self.log.setReadOnly(True);self.log.document().setMaximumBlockCount(3000);self.log.setMinimumHeight(220);pl.addWidget(self.log);self.wineSurface=W.QWidget();self.wineSurface.setAttribute(C.Qt.WidgetAttribute.WA_NativeWindow);self.wineSurface.setMinimumSize(820,500);self.wineSurface.hide();pl.addWidget(self.wineSurface);v.addWidget(progress);v.addStretch()
        v=page();complete,cl=frame('hero',25);cl.addWidget(label('Operazione completata','heading'));self.result=label('—','muted',True);cl.addWidget(self.result);v.addWidget(complete);v.addStretch()
        footer,fl=frame('footer',10);row=W.QHBoxLayout();self.cancel=button('×   Annulla',self.close);row.addWidget(self.cancel);self.status=label('In attesa di un pacchetto','status',True);row.addWidget(self.status,1);self.back=button('‹   Indietro',lambda:self.go(self.index-1));self.next=button('Avanti   ›',lambda:self.go(self.index+1),True);self.install=button('↓   Installa',self.begin,True);self.install.setEnabled(False);row.addWidget(self.back);row.addWidget(self.next);row.addWidget(self.install);fl.addLayout(row);rl.addWidget(footer)
        for i,b in enumerate(self.steps):b.clicked.connect(lambda _,j=i:self.go(j))
        self.go(0)
        if path:C.QTimer.singleShot(0,lambda:self.load(path))
    def go(self,i):
        if self.active and i!=3:return
        if i not in range(5) or (i>0 and not self.ready and i!=3) or (i==3 and not self.active and self.index!=3) or (i==4 and not self.success):return
        self.index=i;self.pages.setCurrentIndex(i);self.steps[i].setChecked(True)
        for j,b in enumerate(self.steps):b.setEnabled(not self.active and (j==0 or self.ready and j in (1,2) or self.success and j==4))
        self.back.setEnabled(not self.active and i in (1,2,3) and not self.success);self.next.setVisible(i<2);self.next.setEnabled(self.ready and not self.active);self.install.setVisible(i==2);self.install.setEnabled(self.ready and not self.active and not self.success)
    def choose(self):
        p,_=W.QFileDialog.getOpenFileName(self,'Apri pacchetto',str(Path.home()),'Pacchetti Orion, Debian e Android (*.oex *.deb *.apk *.exe *.msi *.OEX *.DEB *.APK *.EXE *.MSI)');
        if p:self.load(p)
    def choose_folder(self):
        p=W.QFileDialog.getExistingDirectory(self,'Cartella applicazione Windows già estratta',str(Path.home()))
        if p:self.load(p)
    def load(self,path):
        if self.active or self.job:return
        if self.stage:self.stage.cleanup()
        self.is_apk=Path(path).suffix.lower()=='.apk';self.is_win=Path(path).is_dir() or Path(path).suffix.lower() in ('.exe','.msi');self.win_id=None;self.win_output='';self.winSelect.hide();self.winSelect.clear();self.wineSurface.hide();self.stage=tempfile.TemporaryDirectory(prefix='orion-package-');self.ready=False;self.success=False;self.go(0);self.pick.setEnabled(False);self.pickFolder.setEnabled(False);self.log.clear();self.name.setText(Path(path).name);self.visualIcon.setToolTip('');self.packageInfo.setText(tr('Lettura del pacchetto…'));self.heroHeading.setText(tr('Benvenuto in Orion Installer'));self.subtitle.setText('Orion Executable (.oex)' if Path(path).suffix.lower()=='.oex' else 'Pacchetto Debian (.deb)');icon='windows.png' if self.is_win else 'oex.png' if Path(path).suffix.lower()=='.oex' else 'deb.png'
        for widget,size in ((self.fileicon,94),(self.visualIcon,100)):widget.setPixmap(G.QPixmap(str(A/icon)).scaled(size,size,C.Qt.AspectRatioMode.KeepAspectRatio,C.Qt.TransformationMode.SmoothTransformation))
        if self.is_apk:self.subtitle.setText('Applicazione Android (.apk)')
        if self.is_win:self.subtitle.setText('Applicazione Windows · '+('Cartella' if Path(path).is_dir() else Path(path).suffix.upper()))
        self.dest.setText('Orion Android Runtime · memoria Android' if self.is_apk else 'Percorsi definiti dal pacchetto · radice del sistema /');
        if self.is_win:self.dest.setText(str(windows.base()/'prefixes') if Path(path).is_dir() else str(Path.home()/'Neutron-Prefixes/Programs'))
        self.status.setText('Lettura e verifica del pacchetto…');self.check.setText('Lettura in corso…');self.cancel.setText('×   Annulla');self.version.setText('Versione —')
        for val in self.fields.values():val.setText('—')
        self.desc.setPlainText('Lettura in corso…');self.deps.clear()
        def work():
            if self.is_win:
                result=(windows.stage_windows(path,self.stage.name) if Path(path).is_dir() else neutron_install.stage(path,self.stage.name));return (*result,'',[result[3]['Architecture']])
            if self.is_apk:
                result=android.stage_apk(path,self.stage.name);return (*result,'Presente nel menu' if android.installed_launchers(result[3]['Package']) else '',[result[3]['Architecture']])
            result=stage_package(path,self.stage.name);return (*result,installed_version(result[3]['Package']),native_architectures())
        self.job=self.pool.submit(work)
    def poll(self):
        if not self.job or not self.job.done():return
        job=self.job;self.job=None;self.pick.setEnabled(True);self.pickFolder.setEnabled(True)
        try:
            self.package,self.digest,size,f,current,arch=job.result();self.package_name=f['Package'];self.name.setText(f['Package']);self.heroHeading.setText('Benvenuto in '+{'orion-files':'Orion Files','orion-desktop-environment':'Orion Desktop','orionweb':'OrionWeb','horizon-store':'Horizon Store','aura-music':'Aura Music'}.get(f['Package'],f['Package']));self.version.setText('Versione '+f['Version']);self.heroSubtitle.setText(f.get('Description','Software per OrionOS').split('\n')[0][:140]);self.desc.setPlainText(f.get('Description','Descrizione non disponibile.').replace('\n.\n','\n\n'));self.deps.setPlainText('Dipendenze: '+f.get('Depends','nessuna dichiarata')+'\n'+('Pre-dipendenze: '+f['Pre-Depends'] if f.get('Pre-Depends') else ''))
            for k,val in self.fields.items():val.setText({'Installed':current or 'Non installato','Size':f'{size/1024**2:.2f} MiB / '+(f"{int(f['Installed-Size'])/1024:.2f} MiB" if f.get('Installed-Size','').isdigit() else 'non dichiarata'),'SHA':self.digest[:32]+'\n'+self.digest[32:]}.get(k,f.get(k,'Non dichiarato')))
            self.license.setText(f.get('License',f.get('Copyright','Nessuna licenza dichiarata nei metadati del pacchetto. Consulta la documentazione dello sviluppatore.')));self.packageInfo.setText(f.get('Maintainer','Sviluppatore non dichiarato')+'\n'+f['Architecture']+' · '+self.fields['Size'].text());self.disk.setText('Spazio richiesto dichiarato: '+self.fields['Size'].text()+'   |   Spazio libero su /: '+f'{shutil.disk_usage("/").free/1024**3:.1f} GiB');self.ready=f['Architecture'] in arch;
            if f['Package']=='orion-files' and f['Version']=='1.1.0':
                self.visualIcon.setPixmap(G.QPixmap(str(A/'setup-preview-orion-files-1.1.jpg')).scaled(500,270,C.Qt.AspectRatioMode.KeepAspectRatio,C.Qt.TransformationMode.SmoothTransformation));self.visualIcon.setToolTip('Anteprima reale Orion Files 1.1.0')
            if self.is_apk:
                self.name.setText(f['Name']);self.heroHeading.setText('Benvenuto in '+f['Name']);self.heroSubtitle.setText('Applicazione Android per OrionOS');self.ready=True;self.license.setText('Firma e compatibilità effettiva verificate dal gestore pacchetti Android. Installa soltanto APK di provenienza attendibile.');self.deps.setPlainText('Orion Android Runtime / Waydroid\nABI: '+f['Architecture']+'\nGli APK solo ARM possono richiedere traduzione su x86-64.')
            if self.is_win:
                self.name.setText(f['Name']);self.heroHeading.setText(f['Name']);self.heroSubtitle.setText('Estrazione Windows · '+f['WindowsKind']);self.ready=True;self.license.setText('Importazione dei file, non verifica della licenza o della compatibilità. Nessuna azione del setup, registro o servizio Windows viene eseguita.');self.win_kind=f['WindowsKind'];self.winSelect.addItems([q['rel']+' · '+q['arch'] for q in f['WindowsOptions']]);self.winSelect.show();
                self.deps.setPlainText(f['Description']+'\nScegli l’eseguibile principale nel campo sopra. Wine serve soltanto per l’avvio.');self.check.setText('✓ Payload estratto e intestazione PE verificata · compatibilità runtime da verificare')
            self.install.setText('↓   Aggiorna' if current else '↓   Installa');self.check.setText('✓ Archivio leggibile    ·    ✓ SHA-256 calcolato    ·    '+('✓ Architettura compatibile' if self.ready else '✗ Architettura incompatibile')+'\nFirma sviluppatore non verificata');self.status.setText('Pronto. Premi Avanti per verificare le opzioni.' if self.ready else 'Architettura non compatibile.');
            if self.is_apk:self.check.setText('✓ Manifest APK leggibile · ✓ SHA-256 calcolato\nCompatibilità ABI e firma da verificare durante l’installazione.')
            if self.is_win:self.check.setText('✓ Payload leggibile · SHA-256 calcolato · firma e compatibilità non verificate');self.status.setText('Pronto per importazione nativa dei file.')
            if self.is_win and self.win_kind=='Neutron Setup':
                self.winSelect.hide();self.heroSubtitle.setText('Installazione Windows tramite Neutron');self.license.setText('Il setup originale verrà eseguito come utente normale. Controlla la provenienza e leggi le licenze mostrate dal setup.');self.check.setText('Formato Windows riconosciuto · installazione interattiva');self.status.setText('Pronto per installazione tramite Neutron.');self.deps.setPlainText(f['Depends'])
            self.go(0)
        except Exception as e:self.status.setText('Lettura pacchetto non riuscita: consulta i dettagli sopra.' if self.is_win else str(e));self.check.setText('Pacchetto Windows non valido o non supportato' if self.is_win else 'Pacchetto non valido');self.desc.setPlainText(str(e) if self.is_win else 'Impossibile leggere il pacchetto.');self.ready=False;self.go(0)
    def begin(self):
        if self.active or not self.ready or self.index!=2:return
        if self.is_win and self.win_kind!='Neutron Setup':
            answer=dialogs.question(self,'Conferma importazione Windows','Importare i file senza eseguire il setup? Registro, servizi, runtime e azioni personalizzate potrebbero mancare. '+('Conferma che si tratta di un EXE portatile autonomo, non un installer.' if 'Portable' in self.win_kind else ''))
            if answer!=W.QMessageBox.StandardButton.Yes:return
        self.win_output='';self.neutron_entries=[];self.active=True;self.go(3);self.pick.setEnabled(False);self.pickFolder.setEnabled(False);self.cancel.setEnabled(False);self.progress.show();self.phase.setText('Autorizzazione amministrativa e installazione in corso…');self.status.setText('Attendi il completamento di APT.');self.log.clear()
        self.proc=C.QProcess(self);self.proc.setProcessChannelMode(C.QProcess.ProcessChannelMode.MergedChannels);self.proc.readyReadStandardOutput.connect(self.output);self.proc.finished.connect(self.finished);self.proc.errorOccurred.connect(self.error)
        if self.is_win and self.win_kind=='Neutron Setup':
            answer=dialogs.question(self,'Setup Windows','Eseguire il setup originale tramite Neutron? Il programma avrà i permessi del tuo utente Linux.')
            if answer!=W.QMessageBox.StandardButton.Yes:self.finish_ui(False,'Installazione annullata.');return
            self.wineSurface.show();self.phase.setText('Installazione Neutron in corso. Segui eventuali richieste del setup.');self.status.setText('Backend Neutron · verifica effettiva al termine.');self.proc.start('/usr/bin/python3',['/usr/lib/orion-desktop/neutron_install.py',str(self.package),self.digest,str(int(self.wineSurface.winId())),str(self.wineSurface.width()),str(self.wineSurface.height())])
        elif self.is_win:
            self.phase.setText('Importazione nativa in Program Files…');self.status.setText('Nessun setup Windows in esecuzione.');self.proc.start('/usr/bin/orion-windows',['install',str(self.package),str(self.winSelect.currentIndex()),self.digest])
        elif self.is_apk:
            self.phase.setText('Preparazione del gestore pacchetti Android (senza finestra grafica)…');self.status.setText('Attendi la conferma del gestore pacchetti Android.');self.proc.start(android.RUNTIME,['install',str(self.package)])
        else:
            self.proc.setStandardInputFile(str(self.package));self.proc.start('/usr/bin/pkexec',['--disable-internal-agent','/usr/lib/orion-desktop/orion-install-root',self.digest])
    def output(self):
        text=bytes(self.proc.readAllStandardOutput()).decode('utf-8','replace');self.win_output+=text if self.is_win else '';cursor=self.log.textCursor();cursor.movePosition(G.QTextCursor.MoveOperation.End);cursor.insertText(text);self.log.setTextCursor(cursor);self.log.ensureCursorVisible()
    def error(self,e):
        if e==C.QProcess.ProcessError.FailedToStart:self.finish_ui(False,'Impossibile avviare l’autorizzazione amministrativa.')
    def finished(self,code,status):
        self.output();self.wineSurface.hide();ok=code==0 and status==C.QProcess.ExitStatus.NormalExit
        if self.is_win and self.win_kind=='Neutron Setup':
            m=re.search(r'^ORION_NEUTRON_ENTRIES=(.+)$',self.win_output,re.M)
            if m and ok:
                try:self.neutron_entries=json.loads(m.group(1))
                except ValueError:self.neutron_entries=[]
            ok=ok and bool(self.neutron_entries)
        elif self.is_win:
            m=re.search(r'ORION_WINDOWS_ID=(orion-win-[a-f0-9]{24})',self.win_output);ok=ok and bool(m)
            if ok:self.package_name=m.group(1)
        self.finish_ui(ok,('Collegamento principale registrato nel Fiore; componenti secondari conservati e nascosti. Compatibilità da verificare al primo avvio.' if self.is_win and self.win_kind=='Neutron Setup' else 'Applicazione Windows registrata nel menu. Compatibilità da verificare al primo avvio.' if self.is_win else 'Installazione completata.') if ok else f'Installazione non riuscita o annullata (codice {code}). Consulta i dettagli.')
    def finish_ui(self,ok,msg):
        self.active=False;self.success=ok;self.progress.hide();self.pick.setEnabled(True);self.pickFolder.setEnabled(True);self.cancel.setEnabled(True);self.cancel.setText('Chiudi' if ok else 'Annulla');self.phase.setText(msg)
        if ok:
            # ORION_SNAPSHOT_USER_V1
            try:
                import release_access
                if self.is_win and self.win_kind=='Neutron Setup':release_access.register_user(self.neutron_entries)
                elif self.is_win:release_access.register_user([windows.apps()/(self.package_name+'.desktop')])
                elif self.is_apk:release_access.register_user(android.installed_launchers(self.package_name))
            except Exception as e:msg+=' Bloom: '+str(e)
            if self.desktopOpt.isChecked() or self.startOpt.isChecked():
                try:
                    warning=' · '.join(filter(None,[create_shortcuts(Path(f).stem,self.desktopOpt.isChecked(),self.startOpt.isChecked(),False,True) for f in self.neutron_entries])) if self.is_win and self.win_kind=='Neutron Setup' else create_shortcuts(self.package_name,self.desktopOpt.isChecked(),self.startOpt.isChecked(),self.is_apk,self.is_win);msg+=(' '+warning if warning else '')
                except Exception as e:msg+=' Collegamenti non creati: '+str(e)
            self.result.setText(msg);self.go(4)
        else:self.go(3)
        self.status.setText(msg+(' · Indietro per riprovare.' if not ok and self.is_win else ''))
    def closeEvent(self,e):
        if self.active or self.job:self.status.setText('Attendi il completamento dell’operazione prima di chiudere.');e.ignore();return
        self.pool.shutdown(wait=False,cancel_futures=True)
        if self.stage:self.stage.cleanup()
        e.accept()

class Removal(W.QMainWindow):
    """Use the same native installer and privileged helper for removals."""
    def __init__(self,package,apk=False,win=False):
        self.is_apk=apk;self.is_win=win
        super().__init__();self.setWindowTitle('Orion Installer — Disinstallazione');self.setMinimumSize(640,450);self.resize(900,600);self.setStyleSheet(WIZARD_QSS);self.package=package;self.active=False;self.handoff=False;self.handoff_buffer='';self.success=False;self.removal_log=None;self.pool=concurrent.futures.ThreadPoolExecutor(max_workers=1);self.proc=None
        root=W.QWidget();root.setObjectName('setupRoot');self.setCentralWidget(root);layout=W.QVBoxLayout(root);layout.setContentsMargins(12,12,12,12);layout.addWidget(header('Disinstallazione applicazione'))
        hero=Scenic('setup-package-hero.jpg');hero.setMinimumHeight(125);hl=W.QVBoxLayout(hero);hl.addWidget(label('Disinstalla applicazione','heading'));hl.addWidget(label(android.app_name(package) if apk else package,'heroText',True));layout.addWidget(hero)
        card,cl=frame('card',16);cl.addWidget(label('Verifica di sicurezza','section'));self.status=label('Verifica del pacchetto e delle dipendenze in corso…','muted',True);cl.addWidget(self.status);self.log=W.QPlainTextEdit();self.log.setReadOnly(True);cl.addWidget(self.log,1);layout.addWidget(card,1)
        row=W.QHBoxLayout();self.cancel=button('Annulla',self.close);row.addWidget(self.cancel);row.addStretch();self.remove=button('Disinstalla',self.begin,True);self.remove.setEnabled(False);row.addWidget(self.remove);layout.addLayout(row)
        from package_remove import removal_plan
        self.job=self.pool.submit(self.windows_plan if win else self.android_plan if apk else removal_plan,package);self.timer=C.QTimer(self);self.timer.timeout.connect(self.poll);self.timer.start(100)
    def windows_plan(self,package):
        from windows_remove import describe
        return package,'Windows',describe(package)
    def android_plan(self,package):
        if not android.valid_package(package) or not android.installed_launchers(package):raise ValueError('Applicazione Android non presente nel menu.')
        return package,'Android','Disinstallazione del solo pacchetto '+package+' tramite Android Package Manager.'
    def poll(self):
        if not self.job or not self.job.done():return
        self.timer.stop();job=self.job;self.job=None
        try:
            self.package,version,plan=job.result();self.log.setPlainText(plan);self.status.setText('Versione '+version+' · Verrà rimossa soltanto questa applicazione. Dati personali e dipendenze automatiche conservati.');self.remove.setEnabled(True)
            if self.is_apk:self.status.setText('Verrà rimossa soltanto questa app Android e i suoi dati locali. I componenti di sistema sono protetti.')
            if self.is_win:self.status.setText('Controlla il piano di rimozione Windows. Il comportamento del disinstallatore originale dipende dal produttore.')
        except Exception as e:self.status.setText(str(e))
    def begin(self):
        if self.active or not self.remove.isEnabled():return
        self.active=True;self.remove.setEnabled(False);self.cancel.setEnabled(False);self.status.setText('Disinstallazione Android senza finestra grafica…' if self.is_apk else 'Autorizzazione amministrativa e disinstallazione…');self.log.clear();self.proc=C.QProcess(self);self.proc.setProcessChannelMode(C.QProcess.ProcessChannelMode.MergedChannels);self.proc.readyReadStandardOutput.connect(self.output);self.proc.finished.connect(self.finished);self.proc.errorOccurred.connect(self.error);
        if self.is_win:
            W.QApplication.instance().setQuitOnLastWindowClosed(False)
            self.status.setText('Avvio del disinstallatore originale…')
            try:
                root=Path(os.environ.get('XDG_STATE_HOME') or Path.home()/'.local/state')/'orion-windows'/'removal-logs';root.mkdir(parents=True,exist_ok=True,mode=0o700)
                fd,name=tempfile.mkstemp(prefix='remove-',suffix='.log',dir=root);os.close(fd);self.removal_log=Path(name)
            except OSError:pass
            self.proc.start('/usr/bin/orion-windows',['remove',self.package])
        elif self.is_apk:self.proc.start(android.RUNTIME,['remove',self.package])
        else:self.proc.start('/usr/bin/pkexec',['--disable-internal-agent','/usr/lib/orion-desktop/orion-install-root','--remove',self.package])
    def output(self):
        if not self.proc:return
        text=bytes(self.proc.readAllStandardOutput()).decode('utf-8','replace')
        if self.removal_log:
            try:
                with self.removal_log.open('a',encoding='utf-8') as f:f.write(text)
            except OSError:pass
        if self.is_win and not self.handoff:
            self.handoff_buffer=(self.handoff_buffer+text)[-4096:]
            if re.search(r'(?:^|\n)ORION_REMOVE_HANDOFF\r?\n',self.handoff_buffer):
                self.handoff=True;self.hide()
        self.log.moveCursor(G.QTextCursor.MoveOperation.End);self.log.insertPlainText(text.replace('ORION_REMOVE_HANDOFF',''));self.log.ensureCursorVisible()
    def error(self,e):
        if e==C.QProcess.ProcessError.FailedToStart:self.finish(False,'Autorizzazione non disponibile.')
    def finished(self,code,status):
        self.output();ok=code==0 and status==C.QProcess.ExitStatus.NormalExit;self.finish(ok,'Disinstallazione completata.' if ok else f'Disinstallazione non riuscita o annullata ({code}).')
    def finish(self,ok,msg):
        self.active=False;self.success=ok;self.cancel.setEnabled(True);self.cancel.setText(tr('Chiudi'));self.status.setText(msg)
        if self.is_win:
            W.QApplication.instance().setQuitOnLastWindowClosed(True)
            if ok:
                self.close();W.QApplication.instance().quit()
            else:
                if self.removal_log:self.status.setText(msg+' Log: '+str(self.removal_log))
                self.show();self.raise_();self.activateWindow()
    def closeEvent(self,e):
        if self.active:e.ignore();return
        self.pool.shutdown(wait=False,cancel_futures=True);e.accept()

if __name__=='__main__':
    if os.geteuid()==0:sys.exit('Apri Orion Installer come utente normale.')
    if len(sys.argv)==3 and sys.argv[1]=='--creative':
        from creative_setup import Creative,APPS
        if sys.argv[2] not in APPS:sys.exit(2)
        app=W.QApplication([sys.argv[0]]);app.setApplicationName('orion-installer');app.setDesktopFileName('orion-installer');set_app(app);w=Creative(sys.argv[2]);w.show();rc=app.exec();sys.exit(rc if rc else (0 if w.success else 2))
    app=W.QApplication([sys.argv[0]]);app.setApplicationName('orion-installer');app.setDesktopFileName('orion-installer');set_app(app);w=Removal(sys.argv[2],sys.argv[1]=='--remove-apk',sys.argv[1]=='--remove-win') if len(sys.argv)==3 and sys.argv[1] in ('--remove','--remove-apk','--remove-win') else Installer(sys.argv[1] if len(sys.argv)>1 else None);w.show();rc=app.exec();sys.exit(rc if rc else (0 if not isinstance(w,Installer) or w.success else 2))
