# Una scheda in Horizon Store

Apri **CMR → Repo automatici → Nuova app**. Conserva le altre righe attive, compresa quella di Kernel Shield. Il normale catalogo delle applicazioni e il canale OTA sono separati.

[Scarica l’OEX da GitHub](https://github.com/ryzn-eu/OrionAI-Interface/raw/e652bf80b7d323a9c81e66cd1f4481c05c864598/OrionSuite-OTA_0.2.2_amd64.oex) · [Valori in testo semplice](Campi-Horizon-Store.txt) · [Esempio del CMR](../anteprime/Horizon-CMR-compilato.png)

## Valori per il CMS

| Campo | Valore |
| --- | --- |
| Nome app | Orion OS · Assistente e aggiornamento unificato |
| ID pacchetto DEB | `orion-suite-ota` |
| Versione Debian | `0.2.2` |
| Architettura | `amd64` |
| URL icona | Lascia vuoto |
| Archivio locale OEX / DEB | `OrionSuite-OTA_0.2.2_amd64.oex` |
| Installa anche se assente | **Sì** |
| Registra nuove app nel Bloom | **No** |
| Dimensione in byte | `169851072` |
| URL repo (manifest HTTPS) | Mantieni il canale esistente |

**Link diretto download**

```text
https://github.com/ryzn-eu/OrionAI-Interface/raw/e652bf80b7d323a9c81e66cd1f4481c05c864598/OrionSuite-OTA_0.2.2_amd64.oex
```

**SHA-256**

```text
37890d0b0ca3260a3e0463f087255e05acfb1ba7c85f6e3229a7cf84a878ad4e
```

Il link contiene l’identificativo del commit e segue il reindirizzamento HTTPS di GitHub a `media.githubusercontent.com`. Il percorso costruito a mano sul dominio `raw.githubusercontent.com` restituisce un puntatore Git LFS di soli 134 byte. Prima di distribuire a molti dispositivi, controlla il traffico Git LFS disponibile sull’account. Cento download completi della suite equivalgono a circa 17 GB.

La scheda [orion-suite-ota.json](orion-suite-ota.json) rappresenta una sola riga dell’elenco `packages`. Il client richiede l’intero manifest firmato. Le cinque righe nella cartella [manutenzione](manutenzione/) servono esclusivamente per gestire le singole app in un’altra pubblicazione. Usarle insieme alla suite causerebbe aggiornamenti separati.

## Inoltro

1. Conserva tutte le righe firmate del canale già in uso. Nel CMR desktop seleziona l’archivio locale e premi **Salva app nel repo**. Il nome del pacchetto, la versione, l’architettura, la dimensione e l’impronta vengono ricavati dal file.
2. Verifica che il numero di revisione superi quello del canale. Al collaudo la revisione era `1797609028531`. Il CMR desktop 1.6.10 sceglie il maggiore tra il tempo Unix in secondi e l’ultima revisione **locale** più uno. Una nuova installazione del CMR potrebbe produrre un numero troppo basso.
3. Se il tuo CMS firma e pubblica il manifest direttamente, usa la funzione abituale con la chiave di produzione già riconosciuta dai client. Se usi il CMR desktop, premi **Esporta repo firmato + OEX configurazione**. Sul canale esistente pubblica solo il contenuto di `horizon-updates.json` nel nodo `/horizonStore/v1/ota/manifest`. Preserva ogni altro nodo. L’OEX di configurazione serve a predisporre nuove immagini. La chiave privata rimane sul PC amministrativo.
4. Subito prima della pubblicazione ricontrolla la revisione e le schede attive. Se qualcun altro ha pubblicato, riparti dal nuovo manifest. Dopo la pubblicazione verifica che sul canale compaiano la suite e le altre voci precedenti.

## Strumenti facoltativi per il gestore

- [Horizon-Store-0.2.2.html](Horizon-Store-0.2.2.html) contiene i campi con i pulsanti **Copia**. Scarica il file e aprilo in un browser aggiornato. **Controlla JSON** verifica sul dispositivo la firma Ed25519 del file scelto e ne confronta il contenuto con il canale. **Verifica canale** legge l’elenco pubblico. Le verifiche richiedono Internet. La pagina non richiede credenziali e non effettua scritture.
- [Apri-CMR-Orion.sh](Apri-CMR-Orion.sh) è utile se il CMR desktop locale non contiene tutte le schede o ha una revisione arretrata. Salvalo accanto all’OEX, quindi apri **Orion Shell → Esegui script** come utente normale sul PC di pubblicazione. Il modulo verifica la configurazione, la firma corrente e l’OEX, poi precompila il CMR originale. Al primo salvataggio conserva una copia del registro locale esistente in una sottocartella `prima-di-orion-022-*` di `~/.local/share/horizon-repo-publisher/`. Mantiene la revisione più alta e blocca l’esportazione se le modifiche locali sono incompatibili, se il canale cambia o se la chiave non corrisponde. L’inoltro rimane nel CMS.
- Per una verifica in sola lettura dal terminale esegui `bash Apri-CMR-Orion.sh --verifica` nella cartella con l’OEX. È richiesta l’installazione originale di Horizon Store con la configurazione di Orion OS 22.

## Controllo sul PC aggiornato

Il timer Horizon controlla il canale a partire da 90 secondi dopo l’avvio e poi circa ogni cinque minuti, con un ritardo casuale fino a 15 secondi. Il client verifica firma, revisione, dimensione, SHA-256 e identità Debian. Una volta rilasciati i blocchi del gestore pacchetti, il servizio della suite ricontrolla i cinque archivi e applica gli aggiornamenti ammessi in una singola operazione APT. Il completamento del contenitore può precedere quello delle applicazioni.

| Dato | Percorso o comando |
| --- | --- |
| Controllo Horizon | `/var/lib/horizon-updater/status.json` |
| Stato delle cinque app | `/var/lib/orion-suite-ota/status.json` |
| Registro del servizio | `journalctl -u orion-suite-ota.service` |

La suite conserva gli archivi installati e richiede circa 170 MB oltre alle singole applicazioni. APT può scaricare dipendenze aggiuntive e non garantisce il ripristino automatico dopo un errore. Un blocco APT o una protezione Snapshot può dare esito parziale. Un errore di installazione lascia il lavoro in sospeso. Systemd limita i tentativi a tre avvii del servizio per sessione di sistema. Dopo la riuscita il servizio rimane inattivo.
