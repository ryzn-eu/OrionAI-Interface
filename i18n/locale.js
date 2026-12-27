import names from "./names.json" with { type: "json" };
import aliases from "./aliases.json" with { type: "json" };
export const codes = Object.keys(names);
export function locale(raw) {
  if (
    typeof raw !== "string" ||
    !/^([a-z]{2,3})(-[a-z]{4})?(-([a-z]{2}|[0-9]{3}))?$/i.test(raw)
  )
    return "";
  try {
    const tag = new Intl.Locale(raw);
    const base = aliases[tag.language] || tag.language;
    if (!Object.hasOwn(names, base)) return "";
    return [base, tag.script, tag.region].filter(Boolean).join("-");
  } catch {
    return "";
  }
}
export const routeLocale = (path) => locale(path.replace(/^\/|\/$/g, ""));
export function languageName(tag, display = "en") {
  const valid = locale(tag);
  if (!valid) return "";
  const base = valid.split("-")[0];
  try {
    return (
      new Intl.DisplayNames([display], {
        type: "language",
        fallback: "none",
      }).of(valid) || names[base]
    );
  } catch {
    return names[base];
  }
}
export function languageInstruction(tag) {
  const valid = locale(tag) || "it";
  return (
    "Lingua di risposta: " +
    languageName(valid) +
    " (" +
    valid +
    "). Scrivi in questa lingua anche se la cronologia o il materiale di riferimento sono in altre lingue. Rispetta richieste esplicite di traduzione o di usare una lingua diversa. Lascia invariati codice, nomi propri e identificatori. Se non conosci la lingua richiesta, dichiaralo senza inventare traduzioni."
  );
}
export function detect(regional, browser) {
  const choices = regional.map(locale).filter(Boolean);
  for (const tag of browser.map(locale).filter(Boolean)) {
    const match = choices.find((l) => l.split("-")[0] === tag.split("-")[0]);
    if (match) return match;
  }
  return choices[0] || browser.map(locale).find(Boolean) || "en";
}
