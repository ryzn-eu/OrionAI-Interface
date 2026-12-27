# Orion AI

GitHub Pages pubblica index.html, studio.css e i moduli in dist/. Ricostruire con Node 24, npm ci e npm run build. Eseguire npm test e npm run catalog. Il controllo catalogo interroga soltanto l’elenco pubblico Hugging Face e non esegue inferenze a pagamento.

Avviare python -m http.server 8836 e lanciare python tests/browser.py http://localhost:8836/ con Chromium e Playwright. I test usano la modalità ospite e simulano le risposte dei fornitori per controllare i percorsi UI senza account e senza spese.

## Utilizzo

Per sincronizzare le chat accedere con Google. In Connetti AI inserire un token personale fine-grained di Hugging Face con il solo permesso Make calls to Inference Providers. Il token è tenuto in memoria nella scheda. Non inserirlo in chat o nel repository. La disponibilità dipende da crediti e limiti del provider. Non è inclusa nel piano Cloudflare.

Orion Flash, Orion Advance, Orion Pime e Orion Magicants usano modelli distinti definiti in models.js. Confronto esegue tre chiamate sequenziali per proposta, revisione e sintesi. La cronologia testuale, incluse le revisioni, è sincronizzata con Firebase. Immagini FLUX.1 Schnell e video Wan 2.2 passano per fal.ai tramite Hugging Face. La galleria conserva i file nel browser tramite IndexedDB. Interrompere un lavoro può non annullarne l’addebito remoto.

La modalità Locale usa Qwen 3 1.7B via WebLLM, richiede WebGPU, memoria sufficiente e il download iniziale. Il profilo cambia le istruzioni ma il modello locale rimane lo stesso. Nessun addestramento sui messaggi.

La chiave Groq precedentemente distribuita nel client deve essere revocata dal titolare su console.groq.com/keys. Non sostituirla con una nuova chiave condivisa nel frontend.

## Server

Dopo la build avviare npm start su Node 24. Il server ascolta su 127.0.0.1, porta 8897. Configurare HOST e PORT per il proprio ambiente e usare HTTPS in produzione. Per attivare l’inferenza condivisa impostare HF_TOKEN nei segreti del servizio Node. Il server verifica il token Firebase. I limiti orari in memoria valgono per singola istanza e si azzerano al riavvio. Configurare anche limiti di spesa sul provider. GitHub Pages serve solo la versione statica con Firebase e token personale o WebGPU.
