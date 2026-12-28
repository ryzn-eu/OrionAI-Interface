# Orion OS · Assistente e aggiornamento unificato 0.2.2

[Scarica il pacchetto unico per Horizon Store su Orion OS amd64](https://github.com/ryzn-eu/OrionAI-Interface/releases/download/orion-os-v0.2.2/OrionSuite-OTA_0.2.2_amd64.oex)

## Pannello

La bolla richiama Orion. Un secondo clic sulla stessa icona o un clic fuori dal pannello lo nasconde. La puntina evidenzia lo stato **Fissato** e mantiene Orion in primo piano senza catturare i clic destinati alle altre finestre. Sganciando la puntina il pannello si nasconde. Il richiamo vocale è facoltativo. La scorciatoia Esc rimane disponibile.

## Distribuzione

Il pacchetto orion-suite-ota richiede Horizon Store 1.6.10 o successivo con il relativo servizio su Orion OS amd64 e systemd. Il client verifica il manifest Ed25519 e l'archivio. Una volta concluso il lavoro di Horizon, il servizio orion-suite-ota verifica le cinque identità Debian, le dimensioni, le impronte SHA-256 e la compatibilità Snapshot. Installa Orion AI 0.2.2 e aggiorna le app già presenti in una singola operazione APT.

| Applicazione | Pacchetto | Versione |
| --- | --- | --- |
| Orion Desktop | orion-desktop-environment | 1.0.57 |
| FileHub Pro | filehub-pro | 1.0.14 |
| Orion DocSuite | orion-doc | 1.0.6 |
| Orion Shell | orion-shell | 1.3.4 |

Le app rimosse volontariamente restano assenti. I blocchi APT e le versioni superiori sono rispettati. Possono essere necessarie dipendenze dai repository Debian. APT non garantisce il ripristino automatico dopo un errore. Un blocco o un controllo Snapshot fallito viene segnalato come parziale. Un errore di installazione lascia il lavoro in sospeso. Systemd ritenta fino a tre avvii per sessione di sistema. Una volta completato il lavoro il servizio resta inattivo. I processi già aperti caricano le modifiche al loro prossimo avvio.

Il timer di Horizon controlla il canale dopo l'avvio e ogni cinque minuti circa. Lo stato di Horizon riguarda il contenitore. Per i componenti consultare `/var/lib/orion-suite-ota/status.json` e `journalctl -u orion-suite-ota.service`. Il pacchetto resta installato e occupa circa 171 MB oltre alle app. Gli archivi individuali servono per manutenzione. La variante ARM64 dell'assistente va distribuita separatamente.

## Sorgenti e prove

La directory overlay contiene le modifiche per i pacchetti Orion e i sorgenti del pannello. I modelli vocali, le librerie native e i JAR sono disponibili negli OEX della release. Licenze e attribuzioni sono incluse nel pacchetto dell'assistente. Il codice di integrazione mantiene le regole del menu Bloom Snapshot di Orion OS 22 e il doppio clic sulle immagini ISO in FileHub.

Per ricostruire il contenitore, verificare gli archivi individuali della release con SHA256SUMS e usare `python3 build-suite.py CARTELLA_OEX` su Debian con Python 3.11 o successivo. Lo script usa dpkg-deb. I test di interazione in tests/check-x11.sh richiedono una sessione X11 di prova dedicata, 1600 × 940, Xfwm4, xdotool e il client installato.

La pubblicazione su GitHub rende disponibili i file. Il canale OTA resta sotto il controllo del publisher Horizon e richiede una firma con la chiave già riconosciuta dai client.
