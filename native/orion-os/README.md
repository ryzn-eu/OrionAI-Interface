# Orion OS 22 · Assistente e aggiornamento unificato 0.2.2

**[Scarica OrionSuite-OTA_0.2.2_amd64.oex · 169,9 MB](https://github.com/ryzn-eu/OrionAI-Interface/raw/e652bf80b7d323a9c81e66cd1f4481c05c864598/OrionSuite-OTA_0.2.2_amd64.oex)**

[Impronte SHA-256](https://raw.githubusercontent.com/ryzn-eu/OrionAI-Interface/e652bf80b7d323a9c81e66cd1f4481c05c864598/SHA256SUMS) · [Anteprima Desktop](https://raw.githubusercontent.com/ryzn-eu/OrionAI-Interface/orion-os-v0.2.2/native/orion-os/anteprime/Orion-AI-Desktop.png) · [Pannello fissato in DocSuite](https://raw.githubusercontent.com/ryzn-eu/OrionAI-Interface/orion-os-v0.2.2/native/orion-os/anteprime/Orion-AI-fissato-DocSuite.png) · [Ascolta la voce italiana](https://raw.githubusercontent.com/ryzn-eu/OrionAI-Interface/e652bf80b7d323a9c81e66cd1f4481c05c864598/Voce-Orion.mp3)

Un solo OEX installa Orion AI e aggiorna le quattro applicazioni Orion già presenti. È destinato ai PC Intel e AMD a 64 bit con Orion OS 22, systemd e Horizon Store 1.6.10 o successivo con il servizio OTA compatibile. Le applicazioni rimosse rimangono assenti. I blocchi APT e le versioni superiori sono rispettati.

## Il pannello di Orion AI

Premi la bolla accanto al pannello centrale oppure il pulsante Orion AI in FileHub Pro, DocSuite o Shell. Un secondo clic sulla stessa icona, un clic fuori dal pannello o il tasto Esc lo nascondono. Con la puntina **Fissato** Orion rimane sopra le altre finestre mentre lavori. Quando disattivi la puntina, il pannello si nasconde.

Per il richiamo facoltativo apri **Parla con Orion** e attiva «Ciao Orion» o «Hi Orion». Il riconoscimento vocale e la lettura avvengono sul dispositivo. Il testo inviato alla chat passa al servizio Orion AI.

## Aggiornamento automatico

La pubblicazione dei file su GitHub e l’attivazione del canale Horizon sono due operazioni distinte. Dopo la pubblicazione del manifest firmato, i PC configurati controllano gli aggiornamenti all’avvio e circa ogni cinque minuti. Per ricevere l’OTA gli utenti non devono eseguire script. Riapri le applicazioni per usare le modifiche. Per il nuovo pannello del desktop esci e rientra nella sessione.

**Per chi gestisce Horizon Store** — [Scarica il modulo con registro già compilato](https://github.com/ryzn-eu/OrionAI-Interface/raw/4d8136393db4be973af2288018befc16eeda3270/Canale-Horizon-0.2.2.zip). Estrai il file e apri **Orion Shell → Esegui script → Apri-CMR-Orion.sh** sul PC amministrativo. Il modulo compila il registro con una sola suite e conserva le voci già firmate. Scegli **Firma e pubblica** se Google Cloud CLI è già autorizzata su Firebase, oppure **Firma ed esporta** per il CMS. La firma usa la chiave di produzione esistente.

[Registro JSON](https://github.com/ryzn-eu/OrionAI-Interface/blob/02a6e1f0b63cd6758812138e0bb40b405680f275/native/orion-os/ota/releases.json) · [Codice del modulo](https://github.com/ryzn-eu/OrionAI-Interface/blob/02a6e1f0b63cd6758812138e0bb40b405680f275/native/orion-os/ota/Apri-CMR-Orion.sh) · [Guida del gestore](ota/) · [Verifiche del canale](COLLAUDO.md)

L’archivio contiene **169.851.072 byte**. Usa il collegamento GitHub `/raw/` qui sopra, che segue il reindirizzamento al file Git LFS. Dal dominio `raw.githubusercontent.com` per questo specifico OEX si ottiene un puntatore di 134 byte.

```text
SHA-256  37890d0b0ca3260a3e0463f087255e05acfb1ba7c85f6e3229a7cf84a878ad4e
```

## Componenti inclusi

Questi download individuali servono per la manutenzione. Per distribuire la suite pubblica una sola scheda.

| Applicazione | Pacchetto Debian | Versione | Archivio individuale |
| --- | --- | --- | --- |
| Orion AI | `orion-ai` | 0.2.2 | [Scarica OEX](https://media.githubusercontent.com/media/ryzn-eu/OrionAI-Interface/e652bf80b7d323a9c81e66cd1f4481c05c864598/OrionAI_0.2.2_amd64.oex) |
| Orion Desktop | `orion-desktop-environment` | 1.0.57 | [Scarica OEX](https://raw.githubusercontent.com/ryzn-eu/OrionAI-Interface/e652bf80b7d323a9c81e66cd1f4481c05c864598/OrionDesktop_1.0.57_all.oex) |
| FileHub Pro | `filehub-pro` | 1.0.14 | [Scarica OEX](https://raw.githubusercontent.com/ryzn-eu/OrionAI-Interface/e652bf80b7d323a9c81e66cd1f4481c05c864598/FileHub-Pro_1.0.14_all.oex) |
| Orion DocSuite | `orion-doc` | 1.0.6 | [Scarica OEX](https://raw.githubusercontent.com/ryzn-eu/OrionAI-Interface/e652bf80b7d323a9c81e66cd1f4481c05c864598/OrionDocSuite_1.0.6_all.oex) |
| Orion Shell | `orion-shell` | 1.3.4 | [Scarica OEX](https://raw.githubusercontent.com/ryzn-eu/OrionAI-Interface/e652bf80b7d323a9c81e66cd1f4481c05c864598/OrionShell_1.3.4_all.oex) |

[Orion AI 0.2.2 per ARM64](https://media.githubusercontent.com/media/ryzn-eu/OrionAI-Interface/e652bf80b7d323a9c81e66cd1f4481c05c864598/OrionAI_0.2.2_arm64.oex) è il solo assistente, verificato staticamente. Il canale 1.6.10 di Orion OS 22 accetta `amd64` e `all`.

## Verifiche e assistenza

In una macchina virtuale con Orion OS 22, il timer Horizon ha scaricato la suite una volta e ha aggiornato i cinque componenti. Il secondo controllo non ha reinstallato nulla. La prova ha usato un canale isolato firmato con una chiave di test. Le dipendenze di sistema mancanti possono richiedere ulteriori download da Debian.

[Dettagli del collaudo e della compilazione](https://github.com/ryzn-eu/OrionAI-Interface/blob/orion-os-v0.2.2/native/orion-os/COLLAUDO.md) · [Sorgenti](https://github.com/ryzn-eu/OrionAI-Interface/tree/orion-os-v0.2.2/native/orion-os)
