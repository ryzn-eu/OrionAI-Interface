# Registrazione automatica in Horizon Store

**[Scarica il modulo per il PC di pubblicazione · 103 kB](https://github.com/ryzn-eu/OrionAI-Interface/raw/4d8136393db4be973af2288018befc16eeda3270/Canale-Horizon-0.2.2.zip)** · [Impronta del modulo](https://github.com/ryzn-eu/OrionAI-Interface/raw/4d8136393db4be973af2288018befc16eeda3270/Canale-Horizon-0.2.2.zip.sha256) · [Codice del gestore](Apri-CMR-Orion.sh)

1. Chiudi le altre finestre del CMR. Estrai lo ZIP e apri **Orion Shell → Esegui script → Apri-CMR-Orion.sh** sul PC amministrativo di Orion OS 22, con Horizon Store 1.6.10 e la configurazione originale.
2. Attendi **Registro CMR aggiornato**. Il programma legge il [registro della release](releases.json), controlla il canale firmato e aggiunge solo `orion-suite-ota`. Mantiene Kernel Shield e le altre voci attive. Il collegamento RAW, l’impronta, la dimensione, la versione e le opzioni sono già scritti nel JSON. Se l’OEX è nella cartella viene verificato sul posto, altrimenti viene scaricato da GitHub.
3. Per l’invio diretto seleziona **Firma e pubblica** e conferma. Servono la chiave di produzione già configurata e Google Cloud CLI con un account autorizzato alla scrittura nel database Firebase. Il programma invia il solo manifest firmato, controlla la revisione con `If-Match` e rilegge l’elenco per verificarne la firma e il contenuto.
4. Se l’invio è gestito dal tuo CMS, scegli **Firma ed esporta → Mostra il file firmato**. Pubblica `horizon-updates.json` tramite il CMS, senza modificarlo. **Verifica** rilegge il canale sul server.

[Schermata del modulo](../anteprime/Canale-Horizon.png) · [Registro letto dal CMR](../anteprime/CMR-dal-registro.png)

L’avvio aggiorna il registro **locale** e conserva una copia dell’eventuale versione precedente. L’invio a tutti i PC richiede un’azione esplicita sul computer di pubblicazione. Agli utenti finali basta il normale servizio Horizon attivo.

## Quali file legge Horizon

| File | Funzione |
| --- | --- |
| [releases.json](releases.json) | Registro del CMR. Include il collegamento al manifest e le due schede con i rispettivi collegamenti agli OEX. |
| [anteprima/manifest-da-firmare.json](anteprima/manifest-da-firmare.json) | Bozza leggibile prodotta dalla revisione rilevata al collaudo. Il modulo ne ricalcola il contenuto dalla versione attiva prima di firmare. |
| `horizon-updates.json` | Busta firmata Ed25519 prodotta soltanto sul PC del gestore. È il contenuto accettato dai dispositivi sul nodo `/horizonStore/v1/ota/manifest`. |

Il CMR usa `~/.local/share/horizon-repo-publisher/releases.json`. Le copie locali si trovano nelle sottocartelle `prima-di-orion-022-*`. Le esportazioni sono in `orion-suite-0.2.2/<revisione>/horizon-updates.json`, sempre nella cartella del CMR. La chiave privata rimane sul PC. Lo script controlla l’identità della chiave, evita di sostituire modifiche locali in conflitto e interrompe la scrittura se il canale cambia.

Il file di configurazione di sistema `/etc/horizon-store/updates.json` mantiene l’URL del canale e la chiave pubblica esistenti. Il file del gestore contiene gli indirizzi dei pacchetti. I client accettano questi indirizzi solo dopo aver verificato la firma dell’intero elenco.

## Comandi facoltativi per il PC del gestore

| Comando | Risultato |
| --- | --- |
| `bash Apri-CMR-Orion.sh --verifica` | Controlla canale e pacchetto in sola lettura. |
| `bash Apri-CMR-Orion.sh --prepara` | Genera registro e bozza locali. |
| `bash Apri-CMR-Orion.sh --esporta` | Riserva una nuova revisione e firma la busta sul computer di pubblicazione. |
| `bash Apri-CMR-Orion.sh --pubblica` | Invia esplicitamente la busta firmata in produzione con Google Cloud CLI e ricontrolla il server. |

## Riferimento per la manutenzione

[Scarica l’OEX da GitHub](https://github.com/ryzn-eu/OrionAI-Interface/raw/e652bf80b7d323a9c81e66cd1f4481c05c864598/OrionSuite-OTA_0.2.2_amd64.oex) · [Valori in testo semplice](Campi-Horizon-Store.txt) · [Scheda con verifica del canale](Horizon-Store-0.2.2.html)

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

## Controllo sul PC aggiornato

Il timer Horizon controlla il canale a partire da 90 secondi dopo l’avvio e poi circa ogni cinque minuti, con un ritardo casuale fino a 15 secondi. Il client verifica firma, revisione, dimensione, SHA-256 e identità Debian. Una volta rilasciati i blocchi del gestore pacchetti, il servizio della suite ricontrolla i cinque archivi e applica gli aggiornamenti ammessi in una singola operazione APT. Il completamento del contenitore può precedere quello delle applicazioni.

| Dato | Percorso o comando |
| --- | --- |
| Controllo Horizon | `/var/lib/horizon-updater/status.json` |
| Stato delle cinque app | `/var/lib/orion-suite-ota/status.json` |
| Registro del servizio | `journalctl -u orion-suite-ota.service` |

La suite conserva gli archivi installati e richiede circa 170 MB oltre alle singole applicazioni. APT può scaricare dipendenze aggiuntive e non garantisce il ripristino automatico dopo un errore. Un blocco APT o una protezione Snapshot può dare esito parziale. Un errore di installazione lascia il lavoro in sospeso. Systemd limita i tentativi a tre avvii del servizio per sessione di sistema. Dopo la riuscita il servizio rimane inattivo.
