# Orion AI e Magicants Studio

Il Worker serve il sito, le API e le app pubblicate. La chat e le immagini usano Workers AI. La generazione di video Wan usa fal.ai tramite Hugging Face e richiede il segreto HF_TOKEN sul Worker e un account Orion verificato. Il browser non richiede chiavi personali. Per login e sincronizzazione resta Firebase.

## Cloudflare

Usare Node 24, npm ci, npm run build e npx wrangler deploy. Per Workers Builds impostare npm run build come comando di build. Il deploy usa workers.dev. Collegare orion-ai.it solo dopo aver attivato la zona Cloudflare. Verificare /api/health e fare prove reali di inferenza e pubblicazione. Alcuni modelli richiedono un piano a pagamento. In caso di errore il Worker prova Qwen e Llama. Le richieste pubbliche sono limitate per IP e possono consumare crediti. Controllare i limiti dell’account prima di attivare il traffico.

Magicants usa SQLite in Durable Objects. Il percorso pubblico contiene il primo nome del profilo e il nome del progetto normalizzati alla prima pubblicazione. I nomi sono descrittivi e non attestano l’identità. L’ID dipende dall’account verificato e dal progetto. Le app sono documenti HTML autonomi in sandbox senza rete. Le bozze restano nel browser.

## Verifica

npm test esegue i test su Node 24. Per i test UI servire public/ su localhost e passare l’URL con slash finale a python tests/browser.py. Il test usa Chromium e Playwright con risposte simulate. server.mjs è il server Node alternativo per sviluppo e mantiene il precedente backend opzionale.
