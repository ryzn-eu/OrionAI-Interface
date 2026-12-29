# Orion OS 22 · Pacchetti 0.2.2

Per aggiornare un PC Intel o AMD a 64 bit con Horizon Store 1.6.10 usa soltanto **OrionSuite-OTA_0.2.2_amd64.oex**. Contiene Orion AI e gli aggiornamenti di Orion Desktop, FileHub Pro, DocSuite e Shell. Le applicazioni rimosse volontariamente restano assenti.

[Release e istruzioni](https://github.com/ryzn-eu/OrionAI-Interface/releases/tag/orion-os-v0.2.2) · [Sorgenti](https://github.com/ryzn-eu/OrionAI-Interface/tree/releases/orion-os-0.2.2/native/orion-os)

I pacchetti singoli servono per manutenzione. La versione ARM64 è il solo assistente, distribuito separatamente. Il client Horizon di Orion OS 22 gestisce gli aggiornamenti automatici per amd64.

I tre file più grandi sono in Git LFS. Usa i link di download della release o il pulsante di scaricamento di GitHub. Se hai clonato questo ramo con Git LFS puoi verificare i file con `sha256sum -c SHA256SUMS`. La distribuzione automatica del pacchetto unico richiede la firma del canale Horizon già configurato.

## Per il PC che pubblica gli aggiornamenti

[Scarica il modulo per il canale Horizon](Canale-Horizon-0.2.2.zip) e [controlla la sua impronta](Canale-Horizon-0.2.2.zip.sha256). Estrai lo ZIP e apri `Apri-CMR-Orion.sh` da Orion Shell. Il modulo registra la suite automaticamente e preserva le voci firmate esistenti. Se hai già l’OEX, tienilo accanto allo script. In sua assenza viene scaricato e verificato da GitHub. Gli utenti del sistema ricevono solo l’OEX.
