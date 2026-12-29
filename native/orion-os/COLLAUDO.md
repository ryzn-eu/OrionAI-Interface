# Collaudo di Orion Suite 0.2.2

## Risultato in macchina virtuale

Prova del 28 dicembre 2026 con Orion OS 22 Snapshot amd64, kernel 6.12.121+deb13-amd64, systemd, Horizon Store 1.6.10+chromium1 e filesystem di base in sola lettura. Il servizio Horizon è partito dal timer nella macchina virtuale. L’installazione ha usato un endpoint HTTPS locale, una chiave Ed25519 di prova e un mirror locale delle dipendenze Debian con indici firmati. Il canale di produzione è stato consultato solo in lettura.

| Componente | Prima | Dopo |
| --- | --- | --- |
| Orion AI | Assente | 0.2.2 |
| Orion Desktop | 1.0.54+native1 | 1.0.57 |
| FileHub Pro | 1.0.12 | 1.0.14 |
| DocSuite | 1.0.3 | 1.0.6 |
| Orion Shell | 1.3.1 | 1.3.4 |
| Kernel Shield DirtyWrap | 1.1.3 | 1.1.3 |

Il server di prova ha registrato due letture del manifest e un solo download OEX, quello della suite. APT ha aggiornato quattro applicazioni e installato Orion AI e tredici dipendenze senza rimozioni. Lo stato della suite è risultato `complete` e Orion AI è comparso nel registro delle app autorizzate da Bloom. Al secondo passaggio il log di dpkg e lo stato della suite erano invariati. `dpkg --audit` non ha segnalato problemi.

## Pacchetti e interfaccia

- Tutti e sette gli OEX scaricati da GitHub senza autenticazione corrispondono ai file locali per dimensione, SHA-256 e metadati Debian. Gli archivi nella suite corrispondono byte per byte ai cinque originali. La ricostruzione del contenitore dagli archivi singoli ha prodotto lo stesso SHA-256.
- In una sessione X11 dedicata con Xfwm4 sono stati provati i comandi del [Desktop](anteprime/Orion-AI-Desktop.png), di Orion Shell e di [DocSuite](anteprime/Orion-AI-fissato-DocSuite.png), inclusa la scrittura dietro il pannello fissato. Per FileHub Pro sono stati provati il pulsante, il secondo clic, la scorciatoia e il clic esterno con interfaccia e server del pacchetto in Chromium. Il contenitore grafico WebKitGTK non è stato convalidato in questa prova.
- Due frasi vocali sintetiche italiane e inglesi hanno attivato il rilevatore. Quattro frasi di controllo non lo hanno attivato. La prova non misura la precisione con microfoni, accenti e rumori reali.
- La versione separata ARM64 di Orion AI è stata verificata staticamente, incluse le librerie ELF. La suite OTA è per amd64.
- Il CMR ha esportato in un profilo temporaneo una nuova revisione firmata con una chiave di test. Il verificatore originale ha accettato il manifest aggiornato. I test includono chiave diversa o assente, modifica concorrente, doppioni, schede di manutenzione, archivio alterato, versione superiore, applicazioni assenti e pacchetti bloccati.
- La [scheda per il gestore](ota/) è stata verificata su sei larghezze in Chromium. I dieci pulsanti di copia hanno restituito i valori attesi. Il controllo ha verificato la firma del canale pubblico e rifiutato un contenuto alterato, una firma errata e una revisione arretrata.

## Verifica del registro automatico del 29 dicembre 2026

Il registro firmato letto da Firebase conteneva Kernel Shield 1.1.3, revisione `1797609028531`. I link degli OEX sono stati controllati dal verificatore Horizon e il file della suite corrispondeva all’archivio collaudato. Lo script scaricato da GitHub è stato avviato anche senza JSON e senza pacchetto locale. In un profilo isolato il CMR originale ha letto due voci, il kernel e la suite. Il registro e la bozza generati coincidevano byte per byte con quelli della release.

Il test di pubblicazione ha usato una chiave separata e un servizio Firebase simulato. Ha verificato la firma, la corrispondenza della revisione, le risposte HTTP 403 e 412, la rilettura e un secondo avvio senza scritture duplicate. Nessun test ha effettuato operazioni di scrittura sul canale reale.

## Ricostruzione

Esegui i comandi da `native/orion-os` su Debian 13 con Python 3.11 o successivo, Java 17 o successivo, curl, dpkg-deb e unsquashfs. Il client vocale compreso nei pacchetti usa Python 3.13. Lo script controlla l’impronta di `core.squashfs` di Orion OS 22 del 20 dicembre 2026 e le dipendenze elencate in `assets.lock.json`. Usa le liste di proprietà dpkg per conservare i file delle applicazioni originali e vi applica le modifiche di `overlay`.

```sh
python3 build-components.py ./oex --core /percorso/orion/core.squashfs --arm64
python3 build-suite.py ./oex
```

Per ricostruire solo la suite bastano i cinque OEX individuali per amd64 e all, già verificati con le impronte della release, e il secondo comando. Licenze e attribuzioni delle risorse vocali sono incluse nel pacchetto Orion AI.

## Test locali

Le prove usano i moduli originali `auto_update.py` e `repo_cmr.py` di Horizon Store. Con un’estrazione del pacchetto si può specificare `--store /percorso/usr/lib/horizon-store` per i due test Python. Il primo verifica gli archivi e simula gli effetti sul gestore dei pacchetti. Il secondo usa una sessione grafica di prova, un profilo temporaneo e una chiave effimera. Non esegue pubblicazioni.

```sh
python3 -I tests/check-suite.py ./oex
python3 -I tests/check-cmr.py ./oex
```

Per la prova dell’interazione in una sessione X11 isolata di 1600 × 940 con Xfwm4, xdotool, xprop e Orion AI installato esegui `bash tests/check-x11.sh`. Il test sposta il puntatore e genera clic nella sessione di prova.
