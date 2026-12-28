// The client sends a shortcut identifier only. Never accept a prompt from it.
import { developerGuide } from "./magicants/project.mjs";

const guides = {
  app: developerGuide,
  write:
    "Scrivi direttamente il testo richiesto, adattando registro, lunghezza e formato al pubblico e al canale indicati. Conserva i fatti forniti e distingui le informazioni mancanti. Se si tratta di una revisione, consegna il testo rivisto.",
  analyze:
    "Analizza il problema identificando obiettivo, dati, incognite e vincoli. Confronta le opzioni con criteri coerenti, verifica le ipotesi e concludi con una raccomandazione motivata o un test per decidere.",
  plan: "Organizza la giornata a partire dalle priorità dell’utente. Considera scadenze, durata, spostamenti, pause e impegni fissi. Suggerisci una sequenza realistica, esplicita le stime e segnala eventuali conflitti. Non affermare di aver modificato il calendario.",
  image:
    "Preserve the requested subject and details. Compose a clear image with intentional framing, lighting, palette and texture in the requested style.",
  video:
    "Keep subjects and their motion consistent over time. Use coherent camera movement, lighting and timing. Follow the described sequence and visual style.",
};

export function shortcutGuide({ shortcut, dev, mode, key }) {
  // Support the preceding website version while clients refresh their assets.
  const id = shortcut ?? (dev === true ? "app" : "");
  if (typeof id !== "string" || !Object.hasOwn(guides, id)) return "";
  if (id === "image" || id === "video") return mode === id ? guides[id] : "";
  if (mode !== "chat" || (id === "app" && key !== "mostro")) return "";
  return "\n" + guides[id] + "\n";
}
