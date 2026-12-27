import { readFileSync, writeFileSync } from "node:fs";
import { core } from "./core.js";
import { sections } from "./legal.js";
const groups = [core.it.split("|")],
  known = new Set(groups[0]);
function group(items) {
  let batch = [];
  for (const raw of items) {
    const text = raw.trim();
    if (!text || known.has(text)) continue;
    if (batch.length >= 40 || batch.join("").length + text.length > 1650) {
      groups.push(batch);
      batch = [];
    }
    known.add(text);
    batch.push(text);
  }
  if (batch.length) groups.push(batch);
}
group([
  "Chat",
  "Confronto",
  "Risposte rapide",
  "Testi e documenti",
  "Analisi approfondite",
  "Codice e design",
  "Verifica in tre fasi",
  "Progetta una dashboard per monitorare le spese mensili.",
  "Genera un’immagine",
  "Una città sospesa tra le nuvole, in stile rétro futurista.",
  "Scrivi un testo",
  "Trasforma i miei appunti in una presentazione convincente.",
  "Apri pannello",
  "Chiudi pannello",
  "Scegli modello",
  "Esporta chat",
  "Messaggio",
  "Allega testo o codice",
  "Dettatura",
  "Avvia chat vocale",
  "Proposta, revisione e sintesi · tre richieste",
  "Interrompi e ascolta",
  "Prova gratuita",
  "Nessuna conversazione",
  "Immagine",
  "Video",
  "Chiudi",
  "Account e sincronizzazione",
  "Archivio locale · Ospite",
  "I messaggi, le revisioni e il contenuto degli allegati vengono salvati nella cronologia. I media restano nel browser.",
  "Nessuna conversazione trovata.",
  "Titolo o messaggio…",
  "Nessun risultato",
  "Lingua e area geografica",
  "Che app vuoi creare?",
  "Descrivi l’app che vuoi creare…",
]);
for (const parts of Object.values(sections)) group(parts);
for (const file of ["app.js", "voice.js", "workspace.js", "plans.js"]) {
  const src = readFileSync(file, "utf8");
  const strings = Array.from(src.matchAll(/"(?:[^"\n\\]|\\.)*"/g), (m) => {
    try {
      return JSON.parse(m[0]);
    } catch {
      return "";
    }
  });
  group(
    strings.filter(
      (s) =>
        /^[A-ZÀ-Ü0-9«…↑↓✓]/u.test(s) &&
        /[a-zà-ÿ]{2}/u.test(s) &&
        !/[<>{}\\]|https?:|@cf|^Orion |^Horizon |^Bearer|^Content-|^AbortError|^Arrow|^Escape|^Enter|^Backspace|^Tab$|^Magicants Studio/.test(
          s,
        ) &&
        s.length < 700,
    ),
  );
}
group(JSON.parse(readFileSync("i18n/extra.json")));
writeFileSync("i18n/strings.json", JSON.stringify(groups, null, 1) + "\n");
console.log(groups.map((g, i) => [i, g.length, g[0].slice(0, 20)]));
