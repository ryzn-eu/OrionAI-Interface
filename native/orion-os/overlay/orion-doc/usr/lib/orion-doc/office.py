#!/usr/bin/env python3
from common import *
from editors import Rich,PDF,Sheet,Slides
import formats,subprocess,math,uuid,time
try:
 import horizon_account as horizon
except ImportError:
 horizon=None

import pymupdf as fitz
FILTER='Tutti i documenti (*.docx *.doc *.odt *.rtf *.txt *.md *.html *.pdf *.odoc *.Odoc *.xlsx *.xls *.ods *.csv *.pptx *.ppt *.odp *.fodp);;Documenti di testo (*.docx *.odt *.rtf *.txt *.html);;PDF e Orion Document (*.pdf *.odoc *.Odoc);;Fogli di calcolo (*.xlsx *.xls *.ods *.csv);;Presentazioni (*.pptx *.ppt *.odp)'
class Deck(W.QWidget):
 currentChanged=Signal(int);tabCloseRequested=Signal(int)
 def __init__(self):
  super().__init__();self.bar=W.QTabBar();self.bar.setTabsClosable(True);self.bar.setMovable(False);self.bar.setExpanding(False);self.bar.setUsesScrollButtons(True);self.bar.setElideMode(C.Qt.TextElideMode.ElideRight);self.bar.currentChanged.connect(self._select);self.bar.tabCloseRequested.connect(self.tabCloseRequested);self.stack=W.QStackedWidget();l=W.QVBoxLayout(self);l.setContentsMargins(0,0,0,0);l.addWidget(self.stack)
 def _select(self,i):self.stack.setCurrentIndex(i);self.currentChanged.emit(i)
 def addTab(self,w,ico,title):self.stack.addWidget(w);return self.bar.addTab(ico,title)
 def setCurrentWidget(self,w):self.bar.setCurrentIndex(self.stack.indexOf(w))
 def currentWidget(self):return self.stack.currentWidget()
 def widget(self,i):return self.stack.widget(i)
 def count(self):return self.stack.count()
 def indexOf(self,w):return self.stack.indexOf(w)
 def tabText(self,i):return self.bar.tabText(i)
 def setTabText(self,i,t):self.bar.setTabText(i,t)
 def setTabToolTip(self,i,t):self.bar.setTabToolTip(i,t)
 def removeTab(self,i):
  self.bar.blockSignals(True);w=self.stack.widget(i);self.stack.removeWidget(w);self.bar.removeTab(i);self.bar.blockSignals(False);self._select(self.bar.currentIndex())
class Office(TabsWindow):
 def __init__(self,paths=()):
  super().__init__('Orion DocSuite','Suite di produttività integrata','orion-office');self.tabs.deleteLater();self.tabs=Deck();self.tabs.tabCloseRequested.connect(self.close_tab);self.tabs.currentChanged.connect(self.changed);self.resize(1570,900);self.setMinimumSize(720,480);self.ready=False;self.controls=[];self.sidebar_buttons=[];self.current_ribbon=0;self.recover_id=uuid.uuid4().hex;self.recovery=self.store/'recovery';self.recovery.mkdir(exist_ok=True,mode=0o700)
  root=W.QWidget();root.setObjectName('shell');self.setCentralWidget(root);v=W.QVBoxLayout(root);v.setContentsMargins(4,0,4,0);v.setSpacing(5)
  header=Scenic();header.setMinimumHeight(87);hl=W.QVBoxLayout(header);hl.setContentsMargins(14,5,12,0);hl.setSpacing(4);h=W.QHBoxLayout();logo=W.QLabel();logo.setPixmap(icon('app').pixmap(45,45));h.addWidget(logo);brand=W.QVBoxLayout();brand.setSpacing(0);brand.addWidget(label('Orion DocSuite','brand'));brand.addWidget(label('Suite di produttività integrata','muted'));h.addLayout(brand);h.addStretch();h.addWidget(btn('Apri',self.open_dialog,'flat','open'));h.addWidget(btn('Salva',lambda:self.guarded(lambda:self.save_widget(self.current())),'flat','save'));ai=btn('Orion AI',lambda:self.guarded(self.assistant),'flat');ai.setIcon(G.QIcon(str(Path(__file__).with_name('orion-ai.png'))));ai.setIconSize(C.QSize(25,25));ai.setShortcut(G.QKeySequence('Ctrl+Alt+Space'));ai.setToolTip('Selezione o pagina corrente · Ctrl+Alt+Spazio');ai.setStyleSheet('background:#292c57;border:1px solid #727dd6;border-radius:14px;padding:4px 10px;color:#fff');h.addWidget(ai);h.addWidget(btn('?',self.about,'flat'));
  if horizon and hasattr(horizon,'bind_qt'):h.addWidget(horizon.bind_qt(btn('○',lambda:horizon.open_account(),'flat')))
  hl.addLayout(h);tabrow=W.QHBoxLayout();tabrow.setContentsMargins(108,0,0,0);tabrow.addWidget(self.tabs.bar,1);tabrow.addWidget(btn('+',self.new_menu,'flat'));tabrow.addStretch();hl.addLayout(tabrow);v.addWidget(header)
  self.ribbon,self.ribbonl=box('ribbon',m=6,gap=4);rh=W.QHBoxLayout();self.sections=[]
  for i,t in enumerate(('File','Home','Inserisci','Layout','Riferimenti','Revisione','Visualizza','PDF')):
   b=btn(t,lambda i=i:self.select_ribbon(i));b.setCheckable(True);b.setStyleSheet('QPushButton{background:transparent;border:1px solid transparent;padding:4px 11px;}QPushButton:checked{background:#6240a2;border:1px solid #a87bef;}QPushButton:hover{background:#3a2a57;}');b.setMinimumHeight(27);rh.addWidget(b);self.sections.append(b)
  rh.addStretch();self.command=W.QLineEdit();self.command.setPlaceholderText('Cerca strumenti (Ctrl+Q)');self.command.setMaximumWidth(330);self.command.returnPressed.connect(self.command_search);rh.addWidget(self.command,1);self.ribbonl.addLayout(rh);self.ribbon_scroll=W.QScrollArea();self.ribbon_scroll.setWidgetResizable(True);self.ribbon_scroll.setFixedHeight(89);self.ribbon_scroll.setVerticalScrollBarPolicy(C.Qt.ScrollBarPolicy.ScrollBarAlwaysOff);self.rbody=W.QWidget();self.rbody.setObjectName('rbody');self.rbody.setStyleSheet('QWidget#rbody{background:transparent;}');self.rbl=W.QHBoxLayout(self.rbody);self.rbl.setContentsMargins(2,2,2,2);self.rbl.setSpacing(6);self.ribbon_scroll.setWidget(self.rbody);self.ribbonl.addWidget(self.ribbon_scroll);v.addWidget(self.ribbon)
  self.split=W.QSplitter(C.Qt.Orientation.Horizontal);self.split.setChildrenCollapsible(False);self.sidebar,side_outer=box('sidebar',m=5,gap=0);self.side_scroll=W.QScrollArea();self.side_scroll.setWidgetResizable(True);self.side_scroll.setHorizontalScrollBarPolicy(C.Qt.ScrollBarPolicy.ScrollBarAlwaysOff);self.side_scroll.setStyleSheet('QScrollArea{background:transparent;}');side_inner=W.QWidget();side_inner.setStyleSheet('QWidget#sideInner{background:transparent;}');side_inner.setObjectName('sideInner');self.side_scroll.setWidget(side_inner);side_outer.addWidget(self.side_scroll);sl=W.QVBoxLayout(side_inner);sl.setContentsMargins(2,2,2,2);sl.setSpacing(4);self.sidebar.setMinimumWidth(55);self.sidebar.setMaximumWidth(244)
  for title,ico,fn in [('Documenti','doc',lambda:self.new('doc')),('Fogli di calcolo','sheet',lambda:self.new('sheet')),('Presentazioni','slide',lambda:self.new('slide')),('PDF Studio','pdf',self.pdf_open_dialog),('Modelli','star',self.templates),('Cloud','cloud',self.local_folder),('Recenti','clock',self.recent_dialog)]:
   b=btn(title,fn,'nav',ico);b.setCheckable(True);b.setIconSize(C.QSize(23,23));b.setStyleSheet('padding:6px 9px;');b.setMinimumHeight(36);b.setMaximumHeight(40);b.setProperty('full',tr(title));b.setToolTip(tr(title));sl.addWidget(b);self.sidebar_buttons.append(b)
  sl.addSpacing(10);self.side_cards=[]
  for title,desc,ico,fn in [('Suite completa','Documenti, fogli di calcolo, presentazioni e PDF.','star',self.about),('Cartella sincronizzata','Apri una cartella locale o cloud.','cloud',self.local_folder),('Strumenti di scrittura','Statistiche, ricerca e revisione locale.','edit',self.writing),('Cronologia versioni','Copie locali dei salvataggi.','clock',self.versions),('Modelli professionali','Scegli un modello modificabile.','doc',self.templates)]:
   card,cl=box('card',m=6,gap=3);b=btn(title,fn,'flat',ico);b.setStyleSheet('text-align:left;font-weight:bold;padding:3px;');cl.addWidget(b);desc_label=label(desc,'mini',True);desc_label.setMinimumHeight(25 if len(desc)>36 else 15);cl.addWidget(desc_label);card.setMinimumHeight(59);sl.addWidget(card);self.side_cards.append(card)
  sl.addStretch();
  if horizon:
   self.horizon_side=btn(horizon.title(),lambda:horizon.open_account(),'flat','cloud');sl.addWidget(self.horizon_side);self.horizon_timer=C.QTimer(self);self.horizon_timer.timeout.connect(lambda:self.horizon_side.setText(horizon.title()));self.horizon_timer.start(1500);sl.addWidget(btn('Backup Horizon',lambda:horizon.open_account(True),'flat','cloud'))
  sl.addWidget(label('ORION  /  DOCSUITE 1.0.2','mini'));self.split.addWidget(self.sidebar);self.split.addWidget(self.tabs);self.side_right,rl=box('panel',m=7,gap=7);self.side_right.setMinimumWidth(230);self.side_right.setMaximumWidth(360);self.paneltabs=W.QTabWidget();self.paneltabs.setDocumentMode(True);self.paneltabs.setStyleSheet('QTabBar::tab{min-width:0px;max-width:100px;padding:8px 9px;} QTabWidget::pane{background:#171930;border:0;}');rl.addWidget(self.paneltabs,1)
  self.props=W.QWidget();pl=W.QVBoxLayout(self.props);pl.setContentsMargins(7,9,7,9);pl.addWidget(label('Proprietà','section'));self.proptext=label('','muted',True);pl.addWidget(self.proptext);pl.addWidget(btn('Modifica avanzata',self.advanced,'','edit'));pl.addStretch();self.paneltabs.addTab(self.props,tr('Proprietà'))
  review=W.QWidget();rvl=W.QVBoxLayout(review);rvl.setContentsMargins(7,9,7,9);rvl.addWidget(label('Revisione locale','section'));rvl.addWidget(btn('Cerca',self.find,'','search'));rvl.addWidget(btn('Statistiche',self.writing,'','doc'));rvl.addWidget(btn('Commento',self.comment,'','comment'));rvl.addStretch();self.paneltabs.addTab(review,tr('Revisione'))
  tools=W.QWidget();tools.setStyleSheet('QWidget{background:#171930;} QPushButton{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #2c2549,stop:1 #1c1d36);border:1px solid #554371;border-radius:9px;} QPushButton:hover{background:#513478;border-color:#a76bf5;} QLabel{background:transparent;}');tl=W.QVBoxLayout(tools);tl.setContentsMargins(4,8,4,4);tl.setSpacing(7);intro=W.QHBoxLayout();ic=W.QLabel();ic.setPixmap(icon('pdf').pixmap(40,40));intro.addWidget(ic);intro.addWidget(label('Strumenti PDF avanzati','section',True),1);tl.addLayout(intro);tl.addWidget(label('Modifica, annota, converti e gestisci PDF e ODoc.','muted',True));self.pdf_buttons=[]
  for name,desc,ico,method in [('Modifica PDF','Inserisci o sostituisci testo','edit','edit_menu'),('Annota','Note direttamente sulla pagina','comment','note'),('Evidenzia','Trova ed evidenzia il testo','highlight','highlight'),('Estrai pagine','Salva pagine singole o intervalli','doc','extract'),('OCR','Riconosci testo dalla pagina','ocr','ocr'),('Firma grafica','Inserisci un nome come firma','edit','signature'),('Comprimi PDF','Ottimizzazione senza perdita','merge','compress'),('Unisci / Proteggi','Aggiungi pagine o cifra una copia','lock','merge_menu')]:
   b=btn(tr(name)+'\n'+desc,lambda m=method:self.pdf_tool(m),'','%s'%ico);b.setMinimumHeight(50);b.setStyleSheet('text-align:left;padding:8px;font-size:12px;');tl.addWidget(b);self.pdf_buttons.append(b)
  tl.addStretch();psc=W.QScrollArea();psc.setWidgetResizable(True);psc.setWidget(tools);psc.setHorizontalScrollBarPolicy(C.Qt.ScrollBarPolicy.ScrollBarAlwaysOff);self.paneltabs.addTab(psc,'PDF Tools');self.paneltabs.setCurrentIndex(2);self.split.addWidget(self.side_right);self.split.setStretchFactor(1,1);self.split.setSizes([225,960,330]);v.addWidget(self.split,1)
  status=self.statusBar();self.status=label('Pronto','muted');status.addWidget(self.status,1);self.zoom=label('100%','muted');status.addPermanentWidget(btn('−',lambda:self.zoom_by(-1),'flat'));self.zoomslider=W.QSlider(C.Qt.Orientation.Horizontal);self.zoomslider.setRange(50,180);self.zoomslider.setValue(100);self.zoomslider.setFixedWidth(105);self.zoomslider.valueChanged.connect(self.slider_zoom);status.addPermanentWidget(self.zoomslider);status.addPermanentWidget(btn('+',lambda:self.zoom_by(1),'flat'));status.addPermanentWidget(self.zoom);status.addPermanentWidget(btn('Pannelli',self.toggle_panels,'flat'));self.zoom_prev=100
  for name,fn,key in [('Nuovo',lambda:self.new('doc'),'Ctrl+N'),('Apri',self.open_dialog,'Ctrl+O'),('Salva',lambda:self.save_widget(self.current()),'Ctrl+S'),('Salva come',lambda:self.save_widget(self.current(),True),'Ctrl+Shift+S'),('Cerca',self.find,'Ctrl+F'),('Comandi',self.command.setFocus,'Ctrl+Q'),('Chiudi',lambda:self.close_tab(self.tabs.bar.currentIndex()),'Ctrl+W'),('Esporta PDF',self.export,'Ctrl+Shift+E')]:self.action(name,fn,key)
  self.ready=True;self.select_ribbon(1);self.timer=C.QTimer(self);self.timer.timeout.connect(self.autosave);self.timer.start(45000)
  for p in paths:self.guarded(lambda p=p:self.open_path(p))
  if not self.tabs.count():self.new('doc')
  self.changed()
 def assistant(self):
  try:from orion_assist import show
  except ImportError:
   W.QMessageBox.information(self,'Orion AI','Orion AI non è disponibile. Controlla gli aggiornamenti in Horizon Store.');return
  w=self.current();text='';name='Documento'
  if w:
   name=w.path.name if getattr(w,'path',None) else self.tabs.tabText(self.tabs.indexOf(w))
   if w.kind=='doc':
    cursor=w.edit.textCursor()
    text=cursor.selectedText().replace('\u2029','\n') if cursor.hasSelection() else w.text()
   elif w.kind=='sheet':
    import itertools
    lines=[]
    for row,group in itertools.groupby(sorted(w.table.selectedIndexes(),key=lambda i:(i.row(),i.column()))[:200],key=lambda i:i.row()):
     lines.append('\t'.join(str(i.data() or '') for i in group))
    text='\n'.join(lines) or w.text()
   elif w.kind=='pdf':
    import pymupdf as pdf
    if not (w.doc.permissions & pdf.PDF_PERM_COPY):raise ValueError('Il PDF non permette di copiare il testo.')
    text=w.text();name+=' · pagina '+str(w.page+1)
   else:text=w.text()
  show('Orion DocSuite',text=text[:16000],name=name,toggle=True)
 def resizeEvent(self,e):
  super().resizeEvent(e)
  if not getattr(self,'ready',False):return
  compact=self.width()<1120;self.sidebar.setMaximumWidth(55 if compact else 244)
  for b in self.sidebar_buttons:b.setText('' if compact else b.property('full'));b.setIconSize(C.QSize(23,23))
  for c in self.side_cards:c.setVisible(not compact)
  self.side_right.setVisible(self.width()>=950 and not getattr(self,'hide_panels',False))
 def toggle_panels(self):self.hide_panels=not self.side_right.isVisible();self.side_right.setVisible(not self.hide_panels)
 def command_search(self):
  q=self.command.text().lower().strip();cmds={'salva':lambda:self.save_widget(self.current()),'apri':self.open_dialog,'pdf':self.export,'ocr':lambda:self.pdf_tool('ocr'),'trova':self.find,'cerca':self.find,'stampa':self.print_current,'tabella':self.insert_table,'firma':lambda:self.pdf_tool('signature'),'unisci':lambda:self.pdf_tool('merge'),'nuovo':lambda:self.new('doc')};f=next((v for k,v in cmds.items() if q and q in k),None)
  if f:self.guarded(f)
  else:self.statusBar().showMessage('Nessun comando corrispondente',3000)
 def new_menu(self):
  m=W.QMenu(self)
  for text,k in [('Documento','doc'),('Foglio di calcolo','sheet'),('Presentazione','slide'),('PDF vuoto','pdf')]:m.addAction(tr(text),lambda k=k:self.new(k))
  m.exec(G.QCursor.pos())
 def new(self,k):
  if k=='pdf':d=fitz.open();d.new_page();w=PDF(doc=d,parent=self)
  else:w={'doc':Rich,'sheet':Sheet,'slide':Slides}[k]()
  self.register(w,tr('Senza titolo'),k);return w
 def open_dialog(self):
  paths,_=W.QFileDialog.getOpenFileNames(self,tr('Apri'),' ',FILTER)
  for p in paths:self.guarded(lambda p=p:self.open_path(p))
 def pdf_open_dialog(self):
  p,_=W.QFileDialog.getOpenFileName(self,'PDF Studio','','PDF / ODoc (*.pdf *.odoc *.Odoc)')
  if p:self.guarded(lambda:self.open_path(p))
 def open_path(self,path):
  p=Path(path).absolute()
  for i in range(self.tabs.count()):
   w=self.tabs.widget(i)
   if w.path and Path(w.path)==p:self.tabs.setCurrentWidget(w);return w
  ext=p.suffix.lower();k='pdf' if ext in ('.pdf','.odoc') else 'sheet' if ext in ('.xlsx','.xls','.ods','.csv') else 'slide' if ext in ('.pptx','.ppt','.odp','.fodp') else 'doc'
  if ext not in ('.pdf','.odoc','.xlsx','.xls','.ods','.csv','.pptx','.ppt','.odp','.fodp','.docx','.doc','.odt','.rtf','.txt','.md','.html','.htm','.log'):raise ValueError('Formato non supportato: '+ext)
  W.QApplication.setOverrideCursor(C.Qt.CursorShape.WaitCursor)
  try:w=PDF(p,parent=self) if k=='pdf' else {'doc':Rich,'sheet':Sheet,'slide':Slides}[k](p)
  finally:W.QApplication.restoreOverrideCursor()
  self.register(w,p.name,k);self.remember(p)
  if k=='slide' or (k=='doc' and ext in ('.docx','.doc','.odt','.rtf')):self.statusBar().showMessage('Importazione semplificata: per layout originali usa Modifica avanzata.',10000)
  return w
 def filters(self,w):return {'doc':('Documento Word (*.docx);;OpenDocument (*.odt);;Rich text (*.rtf);;HTML (*.html);;Testo (*.txt)','.docx'),'pdf':('Orion Document (*.odoc);;PDF (*.pdf)','.odoc'),'sheet':('Excel (*.xlsx);;OpenDocument (*.ods);;CSV (*.csv)','.xlsx'),'slide':('PowerPoint (*.pptx);;OpenDocument (*.odp)','.pptx')}[w.kind]
 def save_widget(self,w,force=False):
  if w is None:return False
  f,ext=self.filters(w);path=w.path if not force else None
  if w.kind=='doc' and path and path.suffix.lower() not in ('.docx','.doc','.odt','.rtf','.html','.htm','.txt','.md','.log'):path=None
  if w.kind=='slide' and path and path.suffix.lower() not in ('.pptx','.odp'):path=None
  if w.kind=='sheet' and path and path.suffix.lower() not in ('.xlsx','.ods','.csv'):path=None
  if not path:
   s,sel=W.QFileDialog.getSaveFileName(self,tr('Salva come'),str(w.path or Path.home()/('Documento'+ext)),f)
   if not s:return False
   path=Path(s);m=re.search(r'\*\.([a-z0-9]+)',sel)
   if not path.suffix:path=path.with_suffix('.'+m[1] if m else ext)
  path=Path(path)
  allowed={'doc':{'.docx','.doc','.odt','.rtf','.html','.htm','.txt','.md','.log'},'pdf':{'.pdf','.odoc'},'sheet':{'.xlsx','.ods','.csv'},'slide':{'.pptx','.odp'}}
  if path.suffix.lower() not in allowed[w.kind]:raise ValueError('Estensione non valida per questo editor')
  if path.exists() and w.kind in ('doc','slide','sheet') and path.suffix.lower() not in ('.html','.htm','.txt','.md','.log','.csv'):
   if W.QMessageBox.question(self,'Compatibilità','Il salvataggio nativo può semplificare elementi avanzati. Verrà conservata una copia locale della versione precedente. Continuare?')!=W.QMessageBox.StandardButton.Yes:return False
  if w.kind=='pdf' and w.dirty() and w.doc.get_sigflags() in (1,2,3):
   if W.QMessageBox.question(self,'Firme PDF','Le modifiche possono invalidare le firme digitali esistenti. Continuare e salvare una versione modificata?')!=W.QMessageBox.StandardButton.Yes:return False
  if path.exists():self.backup(path)
  W.QApplication.setOverrideCursor(C.Qt.CursorShape.WaitCursor)
  try:ok=w.save(path)
  finally:W.QApplication.restoreOverrideCursor()
  if ok:
   if w.kind=='doc':(self.recovery/(w.recover_key+'.html')).unlink(missing_ok=True)
   self.remember(path);self.statusBar().showMessage(tr('Salvato')+' · '+path.name,4000)
  return ok
 def close_tab(self,i):
  w=self.tabs.widget(i)
  if w and self.can_close(w):
   if w.kind=='doc':(self.recovery/(w.recover_key+'.html')).unlink(missing_ok=True)
   self.tabs.removeTab(i);w.deleteLater()
  if not self.tabs.count():self.new('doc')
 def closeEvent(self,e):
  for i in range(self.tabs.count()):
   if not self.can_close(self.tabs.widget(i)):e.ignore();return
  for i in range(self.tabs.count()):
   w=self.tabs.widget(i)
   if w.kind=='doc':(self.recovery/(w.recover_key+'.html')).unlink(missing_ok=True)
  e.accept()
 def backup(self,path):
  folder=self.store/'versions';folder.mkdir(exist_ok=True,mode=0o700)
  if path.stat().st_size>100_000_000:return
  name=time.strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:6]+'-'+path.name;atomic(folder/name,path.read_bytes());files=sorted(folder.iterdir(),key=lambda p:p.stat().st_mtime,reverse=True)
  for p in files[35:]:p.unlink(missing_ok=True)
 def export(self):
  w=self.current();
  if not w:return
  p,sel=W.QFileDialog.getSaveFileName(self,tr('Esporta PDF'),str(Path.home()/((w.path.stem if w.path else 'Documento')+'.pdf')),'PDF (*.pdf);;Orion Document (*.odoc)')
  if p:
   p=Path(p);p=p if p.suffix else p.with_suffix('.odoc' if 'ODoc' in sel or 'Orion' in sel else '.pdf')
   if p.suffix.lower() not in ('.pdf','.odoc'):raise ValueError('Scegli PDF o ODoc')
   w.export_pdf(p);self.statusBar().showMessage('Esportato · '+p.name,5000)
 def advanced(self):
  w=self.current()
  if not w:return
  if not w.path or w.dirty():
   if not self.save_widget(w):return
  if w.kind=='pdf':raise ValueError('Usa gli strumenti PDF integrati.')
  subprocess.Popen(['/usr/bin/libreoffice',str(w.path)],start_new_session=True);self.statusBar().showMessage('Editor avanzato esterno aperto. Riapri il documento qui dopo il salvataggio.',8000)
 def recent_dialog(self):self.pick_files('Recenti',[Path(p) for p in self.recent if Path(p).exists()])
 def versions(self):
  p=self.store/'versions';self.pick_files('Versioni locali',sorted(p.iterdir(),reverse=True) if p.exists() else [])
 def pick_files(self,title,paths):
  d=W.QDialog(self);d.setWindowTitle(title);d.resize(650,430);l=W.QVBoxLayout(d);ls=W.QListWidget();l.addWidget(ls);l.addWidget(label('Seleziona un file per aprirlo.','muted'))
  for p in paths:
   i=W.QListWidgetItem(p.name);i.setToolTip(str(p));i.setData(C.Qt.ItemDataRole.UserRole,str(p));ls.addItem(i)
  def go():
   item=ls.currentItem()
   if item:d.accept();self.guarded(lambda:self.open_path(item.data(C.Qt.ItemDataRole.UserRole)))
  l.addWidget(btn('Apri',go,'primary'));ls.itemDoubleClicked.connect(lambda _:go());d.exec()
 def local_folder(self):
  p=W.QFileDialog.getExistingDirectory(self,'Cartella locale / sincronizzata',str(Path.home()))
  if p:self.pick_files('Documenti nella cartella',[x for x in Path(p).iterdir() if x.is_file() and x.suffix.lower() in ('.docx','.odt','.xlsx','.ods','.pdf','.odoc','.pptx','.odp','.txt','.html')])
 def autosave(self):
  for i in range(self.tabs.count()):
   w=self.tabs.widget(i)
   if w.kind=='doc' and w.dirty():
    try:atomic(self.recovery/(w.recover_key+'.html'),w.edit.toHtml().encode())
    except OSError:pass
 def recover(self):self.pick_files('Recupero locale',sorted(self.recovery.glob('*.html'),reverse=True))
 def about(self):W.QMessageBox.information(self,'Orion DocSuite','Orion DocSuite 1.0.6\nSuite nativa Qt6 per Orion OS.\nPDF e ODoc: stesso formato PDF.\nModifica nativa di testo, tabelle, PDF e slide semplici.\nLibreOffice disponibile per modifica avanzata.\nOrion AI disponibile dalla barra superiore. Condivisione del testo solo dopo conferma.')
 def changed(self,*_):
  if not getattr(self,'ready',False):return
  w=self.current();kind=w.kind if w else ''
  for i,b in enumerate(self.sidebar_buttons):b.setChecked(i=={'doc':0,'sheet':1,'slide':2,'pdf':3}.get(kind,-1))
  for b,k in self.controls:b.setEnabled(bool(w and (not k or kind in k)))
  if w:
   text=w.text();self.status.setText(('Pagina '+str(w.page+1)+' di '+str(w.doc.page_count)+'    ·    ' if kind=='pdf' else '')+tr('Parole')+': '+str(len(text.split()))+'    ·    '+tr('Caratteri')+': '+str(len(text))+'    ·    '+('Modifiche non salvate' if w.dirty() else tr('Pronto')));self.proptext.setText(f'{w.path.name if w.path else tr("Senza titolo")}\n\n'+('PDF / Orion Document' if kind=='pdf' else {'doc':'Editor documento','sheet':'Foglio di calcolo','slide':'Presentazione'}[kind])+'\n\n'+str(w.path or 'Non ancora salvato'))
   if kind=='pdf':self.paneltabs.setCurrentIndex(2)
   self.zoom.setText(str(w.zoom if kind=='pdf' else self.zoom_prev)+'%')
  else:self.status.setText(tr('Pronto'));self.proptext.clear()
 def clear_layout(self,l):
  while l.count():
   item=l.takeAt(0)
   if item.widget():item.widget().deleteLater()
   elif item.layout():self.clear_layout(item.layout())
 def group(self,title):
  f,l=box('card',m=4,gap=3);f.setStyleSheet('QFrame#card{background:transparent;border:0;border-right:1px solid #47415e;border-radius:0px;}');h=W.QHBoxLayout();h.setSpacing(4);l.addLayout(h,1);t=label(title,'mini');t.setAlignment(AL.AlignCenter);l.addWidget(t);self.rbl.addWidget(f);return h
 def rb(self,l,t,fn,ico=None,kinds='',compact=False):
  b=btn(t,lambda:self.guarded(fn),'flat' if compact else '',ico);b.setMinimumHeight(24 if compact else 44);b.setMaximumHeight(26 if compact else 54);b.setToolTip(tr(t));l.addWidget(b);self.controls.append((b,kinds));return b
 def select_ribbon(self,i):
  self.current_ribbon=i
  for n,b in enumerate(self.sections):b.setChecked(n==i)
  self.clear_layout(self.rbl);self.controls=[]
  if i==0:
   g=self.group('File');self.rb(g,'Nuovo',self.new_menu,'doc');self.rb(g,'Apri',self.open_dialog,'open');self.rb(g,'Salva',lambda:self.save_widget(self.current()),'save');self.rb(g,'Salva come',lambda:self.save_widget(self.current(),True),'save');self.rb(g,'Esporta PDF',self.export,'pdf');self.rb(g,'Stampa',self.print_current,'print');self.rb(g,'Recupero locale',self.recover,'clock');self.rb(g,'Modifica avanzata',self.advanced,'edit')
  elif i==1:
   g=self.group('Appunti');col=W.QVBoxLayout();col.setSpacing(1);g.addLayout(col);self.rb(col,'Incolla',lambda:self.edit_action('paste'),'copy','doc',True);self.rb(col,'Copia',lambda:self.edit_action('copy'),None,'doc',True);self.rb(col,'Taglia',lambda:self.edit_action('cut'),None,'doc',True)
   g=self.group('Carattere');c=W.QVBoxLayout();c.setSpacing(2);g.addLayout(c);r=W.QHBoxLayout();font=W.QFontComboBox();font.setCurrentFont(G.QFont('DejaVu Sans'));font.setFixedWidth(127);font.currentFontChanged.connect(lambda f:self.rich(lambda w:w.fmt(setFontFamily=f.family())));r.addWidget(font);sz=W.QSpinBox();sz.setRange(6,144);sz.setValue(11);sz.setFixedWidth(58);sz.valueChanged.connect(lambda n:self.rich(lambda w:w.fmt(setFontPointSize=float(n))));r.addWidget(sz);c.addLayout(r);r=W.QHBoxLayout();r.setSpacing(1);c.addLayout(r)
   for t,fn,k in [('G',self.bold,'docsheet'),('C',lambda:self.rich(lambda w:w.fmt(setFontItalic=not w.edit.fontItalic())),'doc'),('S',lambda:self.rich(lambda w:w.fmt(setFontUnderline=not w.edit.fontUnderline())),'doc'),('A',lambda:self.color(False),'doc'),('▰',lambda:self.color(True),'doc')]:self.rb(r,t,fn,None,k,True)
   g=self.group('Paragrafo');c=W.QVBoxLayout();c.setSpacing(2);g.addLayout(c);r=W.QHBoxLayout();r.setSpacing(1);c.addLayout(r)
   for t,a in [('≡',AL.AlignLeft),('≣',AL.AlignHCenter),('≡›',AL.AlignRight),('▤',AL.AlignJustify)]:self.rb(r,t,lambda a=a:self.rich(lambda w:w.align(a)),None,'doc',True)
   r=W.QHBoxLayout();c.addLayout(r);self.rb(r,'• Elenco',lambda:self.rich(lambda w:w.list()),None,'doc',True);self.rb(r,'1. 2.',lambda:self.rich(lambda w:w.list(True)),None,'doc',True)
   g=self.group('Stili');self.rb(g,'Normale',lambda:self.rich(lambda w:w.style(0)),None,'doc');self.rb(g,'Titolo 1',lambda:self.rich(lambda w:w.style(1)),None,'doc');self.rb(g,'Titolo 2',lambda:self.rich(lambda w:w.style(2)),None,'doc')
   g=self.group('Inserisci');self.rb(g,'Tabella',self.insert_table,'sheet','doc');self.rb(g,'Immagine',self.insert_image,'image','docpdf');self.rb(g,'Grafico',self.insert_chart,'chart','docsheet');g=self.group('PDF');self.rb(g,'Esporta PDF',self.export,'pdf');self.rb(g,'OCR',lambda:self.pdf_tool('ocr'),'ocr','pdf');self.rb(g,'Annota',self.comment,'comment','docpdf')
  elif i==2:
   g=self.group('Inserisci');self.rb(g,'Tabella',self.insert_table,'sheet','doc');self.rb(g,'Immagine',self.insert_image,'image','docpdf');self.rb(g,'Grafico',self.insert_chart,'chart','docsheet');self.rb(g,'Commento',self.comment,'comment','docpdf');self.rb(g,'Nuova slide',lambda:self.current().add(), 'slide','slide');self.rb(g,'Nuovo foglio',lambda:self.current().add_sheet(),'sheet','sheet');self.rb(g,'Link',self.insert_link,'edit','doc');self.rb(g,'Data / ora',lambda:self.rich(lambda w:w.edit.insertPlainText(time.strftime('%d/%m/%Y %H:%M'))),None,'doc')
  elif i==3:
   g=self.group('Layout');self.rb(g,'Margini',self.margins,None,'doc');self.rb(g,'Allinea a sinistra',lambda:self.rich(lambda w:w.align(AL.AlignLeft)),None,'doc');self.rb(g,'Centra',lambda:self.rich(lambda w:w.align(AL.AlignHCenter)),None,'doc');self.rb(g,'Ruota pagina',lambda:self.pdf_tool('rotate'),'update','pdf');self.rb(g,'Elimina pagina',lambda:self.pdf_tool('delete_page'),None,'pdf');self.rb(g,'Estrai pagine',lambda:self.pdf_tool('extract'),'doc','pdf')
  elif i==4:
   g=self.group('Riferimenti');self.rb(g,'Cerca',self.find,'search');self.rb(g,'Link',self.insert_link,'edit','doc');self.rb(g,'Statistiche',self.writing,'doc');self.rb(g,'Testo PDF',lambda:self.pdf_tool('text'),'pdf','pdf');self.rb(g,'Verifica firma',lambda:self.pdf_tool('verify_signature'),'lock','pdf');self.rb(g,'Converti in testo',lambda:self.pdf_tool('convert_text'),'doc','pdf')
  elif i==5:
   g=self.group('Revisione');self.rb(g,'Annulla',lambda:self.edit_action('undo'),None,'doc');self.rb(g,'Ripeti',lambda:self.edit_action('redo'),None,'doc');self.rb(g,'Cerca',self.find,'search');self.rb(g,'Sostituisci',self.replace,'edit','doc');self.rb(g,'Commento',self.comment,'comment','docpdf');self.rb(g,'Statistiche',self.writing,'doc');self.rb(g,'Ortografia',self.spellcheck,'doc','doc');self.rb(g,'Versioni',self.versions,'clock')
  elif i==6:
   g=self.group('Visualizza');self.rb(g,'Zoom +',lambda:self.zoom_by(1));self.rb(g,'Zoom −',lambda:self.zoom_by(-1));self.rb(g,'Pannelli',self.toggle_panels);self.rb(g,'Schermo intero',lambda:self.showNormal() if self.isFullScreen() else self.showFullScreen());self.rb(g,'Presenta',lambda:self.current().play(),'slide','slide');self.rb(g,'Modifica avanzata',self.advanced,'edit')
  else:
   g=self.group('Strumenti PDF');
   for t,m,ico in [('Modifica PDF','edit_menu','edit'),('Annota','note','comment'),('Evidenzia','highlight','highlight'),('OCR','ocr','ocr'),('Estrai pagine','extract','doc'),('Firma grafica','signature','edit'),('Unisci','merge','merge'),('Proteggi','protect','lock'),('Comprimi PDF','compress','pdf')]:self.rb(g,t,lambda m=m:self.pdf_tool(m),ico,'pdf')
   self.rb(g,'Esporta PDF',self.export,'pdf')
  self.rbl.addStretch();self.changed()
 def rich(self,fn):
  w=self.current()
  if isinstance(w,Rich):return fn(w)
 def edit_action(self,name):self.rich(lambda w:getattr(w.edit,name)())
 def bold(self):
  w=self.current()
  if isinstance(w,Sheet):w.bold()
  elif isinstance(w,Rich):w.fmt(setFontWeight=400 if w.edit.fontWeight()>=700 else 700)
 def color(self,bg):
  if not isinstance(self.current(),Rich):return
  col=W.QColorDialog.getColor(G.QColor('#edd354' if bg else '#5936b0'),self)
  if col.isValid():self.current().fmt(**{('setBackground' if bg else 'setForeground'):G.QBrush(col)})
 def insert_table(self):
  if not isinstance(self.current(),Rich):return
  r,ok=W.QInputDialog.getInt(self,'Tabella','Righe',3,1,100)
  if ok:
   c,ok=W.QInputDialog.getInt(self,'Tabella','Colonne',3,1,20)
   if ok:self.current().table(r,c)
 def insert_image(self):
  w=self.current()
  if isinstance(w,PDF):w.arm('image');return
  if not isinstance(w,Rich):return
  p,_=W.QFileDialog.getOpenFileName(self,'Immagine','','Immagini (*.png *.jpg *.jpeg *.bmp *.webp)')
  if p:self.guarded(lambda:w.image(p))
 def insert_chart(self):
  w=self.current()
  if isinstance(w,Sheet):w.chart();return
  if not isinstance(w,Rich):return
  s,ok=W.QInputDialog.getText(self,'Grafico','Valori positivi separati da virgola',text='480,540,610,700,810')
  if ok:
   vals=[float(x.strip()) for x in s.split(',')];
   if not 1<=len(vals)<=15 or not all(math.isfinite(x) and x>=0 for x in vals) or max(vals)<=0:raise ValueError('Valori non validi')
   w.chart(vals)
 def insert_link(self):
  w=self.current()
  if not isinstance(w,Rich):return
  url,ok=W.QInputDialog.getText(self,'Link','URL https://')
  if ok and url.startswith(('https://','http://')):
   t=w.edit.textCursor().selectedText() or url;w.edit.textCursor().insertHtml('<a href="'+__import__('html').escape(url,quote=True)+'">'+__import__('html').escape(t)+'</a>')
 def margins(self):
  w=self.current()
  if isinstance(w,Rich):
   n,ok=W.QInputDialog.getInt(self,'Margini','Margine del foglio (px)',46,10,120)
   if ok:w.edit.document().setDocumentMargin(n)
 def find(self):
  w=self.current()
  if isinstance(w,PDF):w.search();return
  if not w:return
  q,ok=W.QInputDialog.getText(self,tr('Cerca'),tr('Testo'))
  if not ok or not q:return
  if isinstance(w,Rich):
   if not w.edit.find(q):cur=w.edit.textCursor();cur.movePosition(G.QTextCursor.MoveOperation.Start);w.edit.setTextCursor(cur);w.edit.find(q)
  elif isinstance(w,Sheet):
   for row in w.model.sheet.iter_rows():
    for c in row:
     if q.casefold() in str(c.value or '').casefold() and c.row<=w.model.nr and c.column<=w.model.nc:w.table.setCurrentIndex(w.model.index(c.row-1,c.column-1));w.table.scrollTo(w.table.currentIndex());return
  elif isinstance(w,Slides):
   for i,s in enumerate(w.slides):
    if q.casefold() in ' '.join(s).casefold():w.list.setCurrentRow(i);return
 def replace(self):
  w=self.current()
  if not isinstance(w,Rich):return
  q,ok=W.QInputDialog.getText(self,'Sostituisci','Cerca testo')
  if not ok or not q:return
  t,ok=W.QInputDialog.getText(self,'Sostituisci','Sostituisci con')
  if not ok:return
  d=w.edit.document();cur=G.QTextCursor(d);cur.beginEditBlock();n=0
  while n<10000:
   found=d.find(q,cur)
   if found.isNull():break
   found.insertText(t);cur.setPosition(found.position());n+=1
  cur.endEditBlock();self.statusBar().showMessage(str(n)+' sostituzioni',4000)
 def comment(self):
  w=self.current()
  if isinstance(w,PDF):w.arm('note')
  elif isinstance(w,Rich):
   t,ok=W.QInputDialog.getMultiLineText(self,'Commento','Nota da inserire nel documento (visibile nel testo)')
   if ok and t:w.edit.textCursor().insertHtml('<span style="color:#7d4ab1;background:#f1e4ff;"> [Nota: '+__import__('html').escape(t)+'] </span>')
 def spellcheck(self):
  w=self.current()
  if not isinstance(w,Rich):return
  if not shutil.which('hunspell'):raise RuntimeError('Installa hunspell e il dizionario della lingua per usare il controllo ortografico.')
  lang={'it':'it_IT','en':'en_US','ro':'ro_RO','de':'de_DE','fr':'fr_FR'}.get(LANG,'it_IT')
  r=subprocess.run(['hunspell','-l','-d',lang],input=w.text(),capture_output=True,text=True,timeout=30)
  if r.returncode:raise RuntimeError(r.stderr or 'Dizionario non disponibile')
  words=list(dict.fromkeys(r.stdout.splitlines()));W.QMessageBox.information(self,'Ortografia',('Possibili errori (verifica manuale):\n'+' · '.join(words[:120])) if words else 'Nessuna parola sconosciuta al dizionario.')
 def writing(self):
  w=self.current();t=w.text() if w else '';W.QMessageBox.information(self,'Statistiche',f'{len(t.split())} parole\n{len(t)} caratteri\n{len(t.splitlines())} righe\nTempo di lettura stimato: {max(1,round(len(t.split())/200))} min')
 def print_current(self):
  w=self.current()
  if not w:return
  try:
   from PyQt6 import QtPrintSupport as P
  except ImportError:
   try:from PySide6 import QtPrintSupport as P
   except ImportError:raise RuntimeError('Modulo di stampa Qt mancante')
  printer=P.QPrinter();d=P.QPrintDialog(printer,self)
  if d.exec()!=W.QDialog.DialogCode.Accepted:return
  if isinstance(w,Rich):w.edit.document().print_(printer)
  else:
   # Use the real rendered PDF and QPainter, with per-page scaling.
   with tempfile.TemporaryDirectory() as td:
    p=Path(td)/'print.pdf';w.export_pdf(p);pdf=fitz.open(p);paint=G.QPainter(printer)
    try:
     for i,pg in enumerate(pdf):
      if i:printer.newPage()
      pix=pg.get_pixmap(matrix=fitz.Matrix(2,2),alpha=False);im=G.QImage(pix.samples,pix.width,pix.height,pix.stride,G.QImage.Format.Format_RGB888).copy();rect=printer.pageRect(P.QPrinter.Unit.DevicePixel);target=im.size();target.scale(rect.size().toSize(),C.Qt.AspectRatioMode.KeepAspectRatio);paint.drawImage(C.QRectF(rect.x(),rect.y(),target.width(),target.height()),im)
    finally:paint.end();pdf.close()
 def pdf_tool(self,m):
  def run():
   w=self.current()
   if not isinstance(w,PDF):
    self.statusBar().showMessage('Apri prima un PDF o ODoc nella suite.',5000);return
   if m=='edit_menu':
    menu=W.QMenu(self);menu.addAction('Inserisci testo',lambda:self.guarded(lambda:w.arm('text')));menu.addAction('Sostituisci testo trovato',lambda:self.guarded(lambda:w.search(replace=True)));menu.addAction('Inserisci immagine',lambda:self.guarded(lambda:w.arm('image')));menu.exec(G.QCursor.pos())
   elif m=='merge_menu':
    menu=W.QMenu(self);menu.addAction('Unisci',lambda:self.guarded(w.merge));menu.addAction('Proteggi con password',lambda:self.guarded(w.protect));menu.addAction('Verifica firma digitale',lambda:self.guarded(w.verify_signature));menu.addAction('Converti in testo modificabile',lambda:self.pdf_tool('convert_text'));menu.addAction('OCR in nuovo documento',lambda:self.pdf_tool('ocr_doc'));menu.exec(G.QCursor.pos())
   elif m in ('note','signature'):w.arm(m)
   elif m=='highlight':w.search(highlight=True)
   elif m=='text':w.show_text(w.text(),'Testo PDF')
   elif m in ('convert_text','ocr_doc'):
    if w.restricted and not w.doc.permissions & fitz.PDF_PERM_COPY:raise PermissionError('Estrazione testo non consentita')
    text=w.ocr_text()[0] if m=='ocr_doc' else '\n\n'.join(pg.get_text() for pg in w.doc);a=self.new('doc');a.edit.setPlainText(text);a.edit.document().setModified(True);self.tab_changed(a)
   else:getattr(w,m)()
  self.guarded(run)
 def zoom_by(self,step):self.zoomslider.setValue(max(50,min(180,self.zoomslider.value()+10*step)))
 def slider_zoom(self,n):
  w=self.current();delta=n-self.zoom_prev;self.zoom_prev=n
  if isinstance(w,PDF):w.zoom=n;w.render()
  elif isinstance(w,Rich) and delta:w.set_zoom((1 if delta>0 else -1)*max(1,abs(delta)//10))
  self.zoom.setText(str(n)+'%')
 def templates(self):
  d=W.QDialog(self);d.setWindowTitle('Modelli Orion');d.resize(580,380);v=W.QVBoxLayout(d);v.addWidget(label('Crea un nuovo documento','brand'));v.addWidget(label('Modelli locali, completamente modificabili.','muted'))
  for t,k in [('Piano strategico','plan'),('Lettera professionale','letter'),('Relazione annuale','report')]:v.addWidget(btn(t,lambda k=k:(d.accept(),self.template(k)),'','doc'))
  v.addWidget(btn('Budget',lambda:(d.accept(),self.budget()),'','sheet'));v.addWidget(btn('Presentazione',lambda:(d.accept(),self.new('slide')),'','slide'));d.exec()
 def template(self,k):
  w=self.new('doc');title,sub,sections={'plan':('Piano Strategico Horizon','Crescita sostenibile, innovazione e valore a lungo termine',['Executive Summary','Obiettivi strategici','Risultati attesi','Prossimi passi']),'letter':('Lettera professionale','Mittente · Destinatario · Data',['Oggetto','Gentile destinatario,','Cordiali saluti']),'report':('Relazione annuale','Periodo di riferimento',['Sintesi','Risultati','Analisi','Conclusioni'])}[k];w.edit.setHtml('<h1 style="color:#542eb0;font-size:28pt;">'+title+'</h1><p style="color:#79728d;font-size:14pt;">'+sub+'</p><hr>'+''.join(f'<h2 style="color:#2e214c;">{i}. {s}</h2><p>Inserisci qui il contenuto.</p>' for i,s in enumerate(sections,1)));w.edit.document().setModified(True);return w
 def budget(self):
  w=self.new('sheet');sh=w.wb.active;sh.append(['Voce','Entrate','Uscite','Saldo']);sh.append(['Gennaio',0,0,'=B2-C2']);sh.append(['Totale','=SUM(B2:B2)','=SUM(C2:C2)','=B3-C3']);w.model.layoutChanged.emit();w.mark()
def main():
 import argparse
 parser=argparse.ArgumentParser(prog='orion-docsuite');parser.add_argument('--diagnose',action='store_true');parser.add_argument('--test-ui',action='store_true',help=argparse.SUPPRESS);parser.add_argument('paths',nargs='*');args=parser.parse_args()
 if os.geteuid()==0 and not args.test_ui:raise SystemExit('Avvia Orion DocSuite come utente normale.')
 print('Orion DocSuite 1.0.6 · Python '+sys.version.split()[0]+' · PyMuPDF '+str(getattr(fitz,'VersionBind','?')),flush=True)
 app=W.QApplication([sys.argv[0]]);app.setStyle('Fusion');dark_palette(app);app.setApplicationName('orion-doc');app.setApplicationDisplayName('Orion DocSuite');app.setApplicationVersion('1.0.6');app.setDesktopFileName('orion-doc');app.setWindowIcon(icon('app'))
 w=Office();area=w.screen().availableGeometry();w.resize(min(1570,area.width()),min(900,area.height()));w.move(area.center()-w.rect().center());w.show();w.raise_()
 # Show the main window before importing files or invoking document converters.
 def open_requested():
  for p in args.paths:w.guarded(lambda p=p:w.open_path(p))
  if args.diagnose:
   print('OK: finestra '+w.windowTitle()+' visibile='+str(w.isVisible())+'; Qt '+C.qVersion()+'; piattaforma '+app.platformName()+'; schede '+str(w.tabs.count()),flush=True)
   C.QTimer.singleShot(100,app.quit)
 C.QTimer.singleShot(0,open_requested)
 return app.exec()
if __name__=='__main__':raise SystemExit(main())
