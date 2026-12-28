# Orion AI e Magicants Studio

Il Worker serve il sito, le API e le app pubblicate. La chat e le immagini usano Workers AI. La generazione di video Wan usa fal.ai tramite Hugging Face e richiede il segreto HF_TOKEN sul Worker e un account Orion verificato. Il browser non richiede chiavi personali. Per login e sincronizzazione resta Firebase.

## Cloudflare

Usare Node 24, npm ci, npm run build e npx wrangler deploy. Per Workers Builds impostare npm run build come comando di build. Il deploy usa workers.dev. Collegare orion-ai.it solo dopo aver attivato la zona Cloudflare. Verificare /api/health e fare prove reali di inferenza e pubblicazione. Alcuni modelli richiedono un piano a pagamento. In caso di errore il Worker prova Qwen e Llama. Le richieste pubbliche sono limitate per IP e possono consumare crediti. Controllare i limiti dell’account prima di attivare il traffico.

Magicants usa SQLite in Durable Objects. Il percorso pubblico contiene il primo nome del profilo e il nome del progetto normalizzati alla prima pubblicazione. I nomi sono descrittivi e non attestano l’identità. L’ID dipende dall’account verificato e dal progetto. Le app HTML precedenti restano disponibili in sandbox senza rete. Le bozze restano nel browser.

## Verifica

npm test esegue i test su Node 24. Per i test UI servire public/ su localhost e passare l’URL con slash finale a python tests/browser.py. Per verificare le conferme dei comandi sui dispositivi eseguire anche python tests/device_ui.py con lo stesso URL. I test usano Chromium e Playwright con risposte simulate. server.mjs è il server Node alternativo per sviluppo e mantiene il precedente backend opzionale.

## Orion, prova e crediti

Le sezioni pubbliche sono [Piani e crediti](https://orion-ai.it/#prezzi), [OrionCodex](https://orion-ai.it/#orioncodex) e [Plugin](https://orion-ai.it/#plugin). Il frontend GitHub Pages interroga il Worker. La copia workers.dev accede direttamente alle stesse API.

La prova termina il 10 gennaio 2027 alle ore 00:00 di Roma. Non genera alcun acquisto. Durante la prova le quote di piano sono sospese, i limiti Cloudflare restano attivi. Dopo la scadenza il Worker calcola i costi in plans.js e applica i limiti nel Durable Object AccountLedger. Gli utenti autenticati usano il proprio UID Firebase verificato, gli ospiti condividono la quota per indirizzo IP. Una richiesta prenota la quota prima dell’elaborazione. Il Worker rilascia la prenotazione in caso di errore. Le prenotazioni rimaste aperte scadono dopo 15 minuti. Il saldo giornaliero viene ricalcolato alla prima richiesta del nuovo giorno. I crediti extra Infinity sono separati.

Per Aura Più, accedere con Google e scegliere l’origine e il codice di licenza. Il Worker consulta il singolo record licenses_v2 di Horizon ID o Horizon Global. Richiede una licenza attiva, corrispondenza dell’email verificata e UID dell’emittente stabile. La verifica si rinnova dopo 15 minuti alla prima richiesta pertinente. In caso di registri protetti servono credenziali di sola lettura lato server, AURA_ID_READ_TOKEN o AURA_GLOBAL_READ_TOKEN. Prevedere la rotazione se i token hanno durata limitata. Prima della vendita verificare che solo l’emittente autorizzato possa convalidare i record. Non rendere i registri pubblici. La preattivazione non costituisce un abbonamento.

Il checkout salva solo una bozza privata per 30 minuti. Prezzi in centesimi di euro. Il file ops/confirm-payment.yml.example è un modello inattivo per un repository amministrativo privato con ambiente GitHub protetto e revisione obbligatoria. GitHub Actions può confermare una bozza dopo verifica indipendente dell’incasso. Non raccoglie pagamenti. Lasciare GITHUB_FULFILLMENT_SECRET non impostato finché non è pronto il sistema di incasso. La conferma richiede lo stesso segreto protetto su Worker e Actions, un riferimento valido e l’importo esatto. Le bozze non sono confermabili durante la prova. Una conferma abilita 30 giorni o un pacchetto da dieci richieste extra. Nessun rinnovo automatico.

## Ambiente OrionCodex

OrionCodex modifica una pagina HTML autonoma fino a 65.000 caratteri. Salva una bozza locale e la versione precedente. L’archivio Firebase opzionale usa users/UID/codexDraft. Impostare regole Firebase che consentano l’accesso solo al proprietario. Prima di inviare un progetto all’agente rimuovere chiavi o dati personali. Le prove con agente possono inviare testo e nomi dei controlli della pagina a Workers AI.

Il binding BROWSER esegue Chromium in isolamento, senza accesso di rete dal progetto. I tre profili verificano avvio ed eventuale scorrimento orizzontale a 1280×800, 412×915 e 390×844. In caso di problemi il generatore può effettuare una correzione e riprovare. Remoto apre una sessione interattiva a fotogrammi, con scadenza dopo 90 secondi di inattività. Test con agente esegue fino a quattro azioni per incarico nella pagina isolata. I clic e il testo manuali sono disponibili anche sui dispositivi esterni configurati.

Per i connettori facoltativi usare solo segreti Cloudflare. Non salvare i valori nel repository, nel browser o nelle variabili pubbliche.

* GITHUB_WORKSPACES è una mappa JSON indicizzata per UID Orion. Ogni voce contiene repo (proprietario/repository), branch, path (file .html), token e write (booleano). Utilizzare token a scadenza con permessi Contents sul solo repository necessario. Abilitare la scrittura solo per un ramo di lavoro dedicato. L’utente deve aprire il file e confermare il commit. GitHub verifica la versione originale, evitando sovrascritture concorrenti.
* DEVICE_SESSIONS è una mappa JSON indicizzata per UID Orion, poi per linux, nativeAndroid o nativeIOS. Ogni sessione contiene url HTTPS completo del gateway WebDriver /session/ID senza slash finale, token Bearer ed expires in formato ISO. Occorrono dispositivi isolati già predisposti, per esempio un desktop con driver compatibile W3C, Android con Appium o un simulatore iOS su macOS con XCUITest. Il gateway deve limitare ogni token alla propria sessione ed eliminarla alla scadenza. La UI invia comandi manuali W3C per tap, tasti, scorrimento e screenshot. Non ospita VM o macOS nel Worker.
* Le API integrate usano il Worker e il Firebase di Orion. I plugin non concedono accesso amministrativo generale agli account. L’importazione di file HTML pubblici da GitHub non richiede token.

Dopo l’aggiornamento eseguire npm test e npm run build. In una copia pulita, npx wrangler deploy --dry-run verifica i binding senza pubblicare. I test unitari usano fixture per licenze e pagamenti.

### Test sui dispositivi collegati

Per abilitare l’agente su una sessione di test isolata aggiungere alla relativa voce di DEVICE_SESSIONS il campo facoltativo `"testControls":{"Aggiungi":"add","Azzera":"reset"}`. Configurare solamente comandi di prova innocui all’interno dell’app, senza account, segreti o acquisti. Il gateway deve confinare le azioni al progetto di test. Su Android e iOS le chiavi tecniche corrispondono ad accessibility id Appium, su Linux agli attributi data-testid nel driver web. Il gateway deve supportare gli endpoint W3C elements, displayed, enabled e click.

Il modello riceve solo la richiesta e i nomi dei comandi ammessi. Ogni proposta richiede conferma per un singolo clic entro 45 secondi. Il Worker ricontrolla sessione, identità dell’elemento, visibilità e disponibilità. Il controllo manuale resta disponibile senza testControls. Queste prove usano un driver simulato nei test automatici.

### Sessione Linux temporanea

Su un host con Multipass e virtualizzazione attiva, predisporre un tunnel Cloudflare dedicato con origine HTTP 127.0.0.1 sulla porta 8765. Conservare il token in un file privato. Avviare da una shell mantenuta aperta.

```sh
ORION_UID=uid-firebase ORION_ORIGIN=https://vm.example.org TUNNEL_FILE=/percorso/privato/token ops/vm.sh
```

Lo script crea una VM Ubuntu dedicata e restituisce il percorso privato di device.json. Integrare la voce UID nel segreto DEVICE_SESSIONS del Worker preservando le altre assegnazioni. Per abilitare i clic con conferma aggiungere alla configurazione linux il campo `"testControls":{"Avvia":"start"}` per il pulsante HTML con data-testid="start". Il gateway avvia soltanto app HTML offline in Chromium. Il browser viene chiuso dopo 30 minuti e lo script elimina la propria VM. Rimuovere la voce scaduta e il file locale dopo l’uso. Se l’host si arresta durante la sessione verificare con multipass list ed eliminare la VM residua.

Per verificare il gateway senza tunnel usare python3 tests/linux_gateway.py con Playwright e Chromium installati. La miniatura remota si aggiorna ogni 1,6 secondi quando la scheda è visibile e libera da comandi. Durante le prove web il Worker invia anche una schermata dopo ogni azione. Il passaggio di controllo interrompe le azioni successive dell’agente web, ma un clic già inviato può terminare.

## Crea app con Magicants DEV

Crea app seleziona Magicants nella chat corrente. Il pulsante di invio mostra il simbolo verde di sviluppo. Le sei scorciatoie conservano la bozza e inviano solo un identificatore con il messaggio. Il server seleziona le istruzioni associate. La selezione manuale del modello o una nuova chat disattivano la scorciatoia. L’anteprima esegue il componente TSX in un iframe isolato, con React e un modulo Rust compilato in WebAssembly. Le istruzioni per ricompilare il modulo sono nella prima riga di magicants/engine.rs. Il build ordinario usa il binario incluso.

La pubblicazione richiede l’account Orion e la conferma dell’autore. Il codice pubblicato è pubblico. Il progetto mantiene lo stesso URL durante gli aggiornamenti. Il componente può usare una sola chiamata a useCloudState per memorizzare un documento JSON per browser. L’anteprima è temporanea. In produzione, la pagina esterna inoltra gli aggiornamenti al Durable Object SQLite del progetto. Ogni browser conserva in localStorage un identificatore casuale che consente l’accesso ai suoi dati. Cancellandolo si perde l’accesso. Evitare dati sensibili. Limiti per progetto di 1.000 identificatori con dati e 64 KiB di JSON per identificatore. Il ritiro elimina i dati. Le modifiche allo schema richiedono compatibilità con i dati precedenti.

Il codice generato gira nel browser. Il Worker fornisce l’API predefinita per la persistenza e non esegue codice server arbitrario. Il modulo Rust offre percent, money e hash. Per verificare l’interfaccia avviare un server statico sulla directory public dopo npm run build e passare il relativo URL con slash finale a python3 tests/dev_ui.py.

## Lingue e informative

Le rotte /it, /ro e le altre lingue usano codici ISO 639 e varianti BCP 47. Il percorso ha priorità sulla preferenza salvata. Alla prima visita senza selezione, /api/locale restituisce le lingue associate da CLDR al Paese stimato da Cloudflare. Il browser sceglie fra le lingue nazionali. Se la stima non è disponibile viene usata la lingua del browser. La scelta automatica è ripristinabile dal selettore in alto.

Eseguire node i18n/generate.mjs per aggiornare il catalogo ISO, le corrispondenze territoriali e le pagine di ingresso GitHub Pages. I codici meno comuni sono gestiti dalla pagina 404 personalizzata su GitHub Pages. Il Worker e il server Node riconoscono direttamente le rotte linguistiche. Eseguire node i18n/extract.mjs dopo le modifiche ai testi, verificare i gruppi, aggiornare i dizionari e cambiare la versione della cache del sito e del Worker se cambia l’ordine dei gruppi.

Le etichette principali usano traduzioni integrate. Altri testi predefiniti sono tradotti su richiesta da Workers AI e conservati in cache per una settimana. Il browser invia solo il codice lingua e il numero del gruppo di stringhe dell’interfaccia. Le chat e i dati privati non sono usati come input del servizio di traduzione dell’interfaccia. La disponibilità e la qualità dipendono dai modelli. Le traduzioni automatiche non sostituiscono la revisione linguistica o legale.

Le sezioni #legal, #privacy, #cookies e #horizon descrivono le funzioni del sito e rimandano al Gruppo Horizon. L’organizzazione deve verificare identità e contatti del titolare, basi giuridiche, conservazione, trasferimenti e procedure di esercizio dei diritti per la propria configurazione. Il codice non certifica la conformità normativa.

I progetti nativi e i limiti delle versioni di prova sono descritti in native/README.md.
