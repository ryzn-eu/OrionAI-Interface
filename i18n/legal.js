export const sections = {
  legal: [
    "Note legali",
    "Orion AI è una divisione di Telecom Orion nel Gruppo Horizon. Il gruppo indica S. Brotto Holding per la direzione e S.B. Horizon per le attività operative, con sede legale a Stănești, Giurgiu, Romania, e sede italiana a San Gervasio Bresciano (BS).",
    "Le risposte dell’IA possono contenere errori. Verifica le informazioni importanti prima di utilizzarle. Controlla il codice e i diritti sui materiali prima di pubblicare. Non caricare credenziali o contenuti che non sei autorizzato a condividere.",
    "I contenuti pubblicati nel forum e le app condivise tramite link sono accessibili ad altre persone. Il codice di un’app pubblica è visibile. Puoi ritirare un’app dal progetto di origine.",
    "I nomi e i marchi appartengono ai rispettivi titolari. Le licenze dei componenti open source restano applicabili. Per informazioni sul gruppo e per contatti consulta i siti ufficiali.",
  ],
  privacy: [
    "Privacy",
    "Quando invii una richiesta, Orion trasmette al servizio di elaborazione il messaggio, gli allegati testuali e il contesto necessario della chat. Cloudflare gestisce l’infrastruttura, l’inferenza e i limiti di utilizzo. La rete riceve l’indirizzo IP. Per suggerire la lingua Orion usa il Paese stimato da Cloudflare, senza chiedere la posizione precisa.",
    "In modalità ospite la cronologia resta nel browser. Con l’accesso Google, Firebase gestisce l’identità e sincronizza conversazioni, note e attività. Gli allegati testuali fanno parte della cronologia. I file multimediali generati vengono archiviati nel browser.",
    "La voce usa i servizi del dispositivo o del browser. Se accetti la trascrizione alternativa, l’audio viene inviato a Cloudflare. Puoi terminare la chat vocale e revocare il microfono nelle impostazioni del dispositivo.",
    "Le funzioni facoltative possono inviare contenuti a GitHub per i progetti, a Hugging Face e fal.ai per i video o agli ambienti remoti per le prove. Le app Magicants pubblicate possono salvare dati su Cloudflare associati a un identificatore del browser.",
    "Puoi esportare le conversazioni e cancellare le chat dall’interfaccia. La cancellazione dei dati locali non elimina le copie sincronizzate. Per domande su accesso, rettifica, cancellazione, portabilità, limitazione o opposizione contatta Horizon tramite i canali ufficiali. Puoi rivolgerti all’autorità di controllo competente.",
  ],
  cookies: [
    "Cookie e dati locali",
    "Orion usa localStorage per le preferenze, la lingua, la cronologia degli ospiti e le bozze. IndexedDB conserva i contenuti multimediali. Alcune operazioni usano sessionStorage fino alla chiusura della scheda.",
    "Google e Firebase possono usare cookie e memoria locale per autenticazione e sicurezza. Cloudflare e il servizio di hosting possono trattare dati tecnici di connessione. Il codice di Orion non imposta cookie pubblicitari.",
    "Puoi modificare la lingua dalle impostazioni. Per rimuovere i dati del sito usa i controlli privacy del browser. Questa operazione può disconnetterti e farti perdere chat, file e bozze locali. Esporta prima i contenuti da conservare.",
    "La pubblicazione delle app usa un identificatore casuale per browser. Eliminandolo si perde l’accesso ai dati associati. Il ritiro del progetto elimina i dati dei visitatori dal relativo archivio.",
  ],
  horizon: [
    "Gruppo Horizon",
    "Secondo la cronologia del gruppo, Sebastian Brotto e il suo team avviarono Orion AI il 28 dicembre 2019. La prima versione stabile fu presentata da New Horizon a Giurgiu, in Romania, nel settembre 2021.",
    "Orion AI fa parte dell’ecosistema Aura. Horizon indica il 28 dicembre 2026 come data della nuova generazione di Orion. La disponibilità delle funzioni dipende dal servizio attivo e dal piano.",
  ],
};
export function legalPage(key, show) {
  if (!Object.hasOwn(sections, key)) return;
  const [title, ...copy] = sections[key],
    box = document.createElement("section");
  box.className = "legalCopy";
  for (const text of copy) {
    const p = document.createElement("p");
    p.textContent = text;
    box.append(p);
  }
  for (const [name, url] of [
    ["Horizon Global", "https://sb-horizon.eu/"],
    ["Horizon Italia", "https://sb-horizon.it/"],
    ["Cloudflare", "https://www.cloudflare.com/privacypolicy/"],
    ["Google", "https://policies.google.com/privacy"],
    ["Firebase", "https://firebase.google.com/support/privacy"],
  ]) {
    const a = document.createElement("a");
    a.href = url;
    a.textContent = name;
    a.target = "_blank";
    a.rel = "noopener noreferrer";
    box.append(a);
  }
  show(title, box);
}
