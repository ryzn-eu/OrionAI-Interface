import { iso6393 } from "iso-639-3";
import { readFileSync, writeFileSync, mkdirSync } from "node:fs";
const cldr = JSON.parse(
  readFileSync("node_modules/cldr-core/supplemental/territoryInfo.json"),
).supplemental.territoryInfo;
const names = {},
  aliases = {},
  countries = {};
for (const entry of iso6393) {
  const key = entry.iso6391 || entry.iso6393;
  names[key] = entry.name;
  if (entry.iso6391) aliases[entry.iso6393] = key;
}
for (const [country, entry] of Object.entries(cldr)) {
  const rows = Object.entries(entry.languagePopulation || {})
    .filter(([code]) => names[code.split("_")[0]])
    .sort((a, b) => +b[1]._populationPercent - +a[1]._populationPercent);
  const supported = rows.filter(([, v]) =>
    ["official", "de_facto_official"].includes(v._officialStatus),
  );
  const options = (supported.length ? supported : rows.slice(0, 1)).map(
    ([code]) => code.replaceAll("_", "-"),
  );
  if (options.length) countries[country] = options;
}
Object.assign(countries, {
  TW: ["zh-Hant", "nan-Hant", "hak-Hant"],
  HK: ["zh-Hant", "en", "yue"],
  MO: ["zh-Hant", "pt"],
  CN: ["zh"],
  BR: ["pt-BR"],
  PT: ["pt-PT"],
  GB: ["en-GB"],
  US: ["en-US"],
  IN: ["hi", "en", ...countries.IN.filter((x) => !["hi", "en"].includes(x))],
});
for (const [key, value] of Object.entries({ names, aliases, countries }))
  writeFileSync("i18n/" + key + ".json", JSON.stringify(value) + "\n");
const routes = [
  ...Object.keys(names).filter((k) => k.length === 2),
  "zh-Hans",
  "zh-Hant",
  "zh-CN",
  "zh-TW",
  "pt-BR",
  "pt-PT",
  "en-US",
  "en-GB",
  "es-MX",
  "fr-CA",
  "sr-Latn",
  "fil",
  "yue",
  "ckb",
  "ast",
  "haw",
  "ceb",
  "gsw",
  "sco",
  "mai",
  "bho",
  "kok",
  "sat",
  "doi",
  "mni",
];
const stub =
  '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Orion AI</title><script src="/language-route.js"></script><noscript><a href="/">Orion AI</a></noscript>\n';
for (const code of routes) {
  mkdirSync(code, { recursive: true });
  writeFileSync(code + "/index.html", stub);
}
writeFileSync("404.html", stub);
