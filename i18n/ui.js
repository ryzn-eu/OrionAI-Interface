import english from "./en.json" with { type: "json" };
import { codes, locale, routeLocale, languageName, detect } from "./locale.js";
import { core } from "./core.js";
import groups from "./strings.json" with { type: "json" };
import { sections, legalPage } from "./legal.js";

const api =
  location.hostname === "orion-ai.it"
    ? "https://orionai-interface.dev-ryzn.workers.dev"
    : location.origin;
const local = ["localhost", "127.0.0.1"].includes(location.hostname);
const saved = () => locale(localStorage.getItem("orion.language"));
const path = () => routeLocale(location.pathname);
export let active =
  path() || saved() || (local ? "it" : detect([], navigator.languages));
const sourceMap = new Map(),
  initial = core.en.split("|");
groups.forEach((g, i) => g.forEach((s, j) => sourceMap.set(s, [i, j])));
const store = new Map(),
  original = new WeakMap(),
  attrs = ["placeholder", "title", "aria-label"];
let manual = !!(path() || saved()),
  onChange;
const cacheKey = (lang, id) => "orion.ui.4." + lang + "." + id;
function load(lang, id) {
  const key = cacheKey(lang, id);
  if (store.has(key)) return store.get(key);
  try {
    const hit = JSON.parse(localStorage.getItem(key));
    if (
      hit?.expires > Date.now() &&
      Array.isArray(hit.values) &&
      hit.values.length === groups[id].length
    ) {
      store.set(key, hit.values);
      return hit.values;
    }
  } catch {}
  store.set(key, null);
  if (local && !path()) return null;
  fetch(
    api + "/api/ui?lang=" + encodeURIComponent(lang) + "&group=" + id + "&v=4",
  )
    .then(async (r) => {
      if (!r.ok) throw Error();
      const values = await r.json();
      if (!Array.isArray(values) || values.length !== groups[id].length)
        throw Error();
      store.set(key, values);
      if (active === lang) refresh();
      try {
        localStorage.setItem(
          key,
          JSON.stringify({ values, expires: Date.now() + 604800000 }),
        );
      } catch {}
    })
    .catch(() => {
      setTimeout(() => {
        store.delete(key);
        if (active === lang && !document.hidden) refresh();
      }, 65000);
    });
  return null;
}
export function t(text) {
  if (active === "it" || !text) return text;
  if (
    [
      "Orion",
      "OrionCodex",
      "Orion Chat",
      "Infinity",
      "Plus",
      "Premium",
      "Free",
      "Firebase",
      "GitHub",
      "Cloudflare",
      "Aura Più",
    ].includes(text)
  )
    return text;
  const found = sourceMap.get(text);
  if (!found) return text;
  const [id, index] = found;
  const base = active.split("-")[0];
  const builtIn = core[base];
  if (id === 0 && builtIn && !/^zh-(Hant|TW|HK)/.test(active))
    return builtIn.split("|")[index];
  const fallback = english[text] || (id === 0 ? initial[index] : text);
  if (base === "en") return fallback;
  return load(active, id)?.[index] || fallback;
}
function patch(item, attr) {
  const value = attr ? item.getAttribute(attr) : item.nodeValue;
  if (!value?.trim()) return;
  const previous = original.get(item) || {};
  const raw = previous[attr]?.out === value ? previous[attr].raw : value;
  const src = raw.trim();
  const suffix = src.match(/^([0-9]+ )(.+)$/);
  let translated;
  if (sourceMap.has(src)) translated = t(src);
  else if (suffix && sourceMap.has(suffix[2]))
    translated = suffix[1] + t(suffix[2]);
  else if (src.startsWith("✓ ") && sourceMap.has(src.slice(2)))
    translated = "✓ " + t(src.slice(2));
  else return;
  const out = raw.replace(src, () => translated);
  previous[attr] = { raw, out };
  original.set(item, previous);
  if (out !== value) {
    if (attr) item.setAttribute(attr, out);
    else item.nodeValue = out;
  }
}
function refresh() {
  const walk = document.createTreeWalker(
    document.body,
    NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT,
    {
      acceptNode(n) {
        if (
          n.nodeType === 1 &&
          n.matches(
            'svg,script,style,pre,code,[translate="no"],.user,#history button,#voiceText,#attachment,.operations .request,.message.ai>div:not(.activity,.meta,.devProject,.devWelcome)',
          )
        )
          return NodeFilter.FILTER_REJECT;
        return NodeFilter.FILTER_ACCEPT;
      },
    },
  );
  while (walk.nextNode()) {
    const n = walk.currentNode;
    if (n.nodeType === 3) patch(n, "");
    else for (const attr of attrs) if (n.hasAttribute(attr)) patch(n, attr);
  }
}
function apply(next, push = false) {
  active = next;
  document.documentElement.lang = next;
  const info = new Intl.Locale(next);
  document.documentElement.dir =
    (info.getTextInfo?.() || info.textInfo)?.direction ||
    (/^(ar|he|fa|ur|ps|dv|yi|ckb)(-|$)/.test(next) ? "rtl" : "ltr");
  const target = "/" + next + location.search + location.hash;
  if (!local || path() || push)
    history[push ? "pushState" : "replaceState"](null, "", target);
  document.getElementById("localeCode").textContent = next.toUpperCase();
  onChange(next);
  refresh();
}
async function auto() {
  manual = false;
  try {
    const res = await fetch(api + "/api/locale", {
      cache: "no-store",
      signal: AbortSignal.timeout(4500),
    });
    const { languages } = await res.json();
    if (!manual) apply(detect(languages, navigator.languages));
  } catch {
    if (!manual) apply(detect([], navigator.languages));
  }
}
export function languagePicker(close) {
  const box = document.createElement("section"),
    search = document.createElement("input"),
    list = document.createElement("div"),
    automatic = document.createElement("button");
  box.className = "localePicker";
  search.type = "search";
  search.placeholder = "Cerca una lingua…";
  search.ariaLabel = "Cerca una lingua…";
  list.className = "localeList";
  list.translate = false;
  automatic.textContent = "Automatica";
  automatic.onclick = () => {
    localStorage.removeItem("orion.language");
    close();
    auto();
  };
  const common = [
    active,
    "it",
    "en",
    "ro",
    "es",
    "fr",
    "de",
    "pt",
    "pt-BR",
    "zh",
    "zh-Hant",
    "ar",
    "ru",
    "hi",
    "ja",
    "ko",
    "tr",
    "uk",
    "pl",
    "nl",
    "id",
    "bn",
    "sw",
    "vi",
    "fa",
    "he",
  ];
  const entries = [
    ...new Set([...common, ...codes.filter((c) => c !== "und")]),
  ];
  const display = new Intl.DisplayNames([active], {
    type: "language",
    fallback: "none",
  });
  let size = 50;
  function draw() {
    list.replaceChildren();
    const q = search.value.trim().toLowerCase();
    let count = 0;
    for (const code of new Set([locale(q), ...entries])) {
      if (!code) continue;
      const label = display.of(code) || languageName(code);
      if (
        q &&
        !code.startsWith(q) &&
        !label.toLowerCase().includes(q) &&
        !languageName(code).toLowerCase().includes(q) &&
        !languageName(code, code).toLowerCase().includes(q)
      )
        continue;
      if (++count > size) {
        const more = document.createElement("button");
        more.textContent = "… +50";
        more.onclick = () => {
          size += 50;
          draw();
        };
        list.append(more);
        break;
      }
      const b = document.createElement("button");
      b.dir = "auto";
      b.textContent = label + " · " + code + (code === active ? " ✓" : "");
      b.onclick = () => {
        manual = true;
        localStorage.setItem("orion.language", code);
        close();
        apply(code, true);
      };
      list.append(b);
    }
    if (!count) list.textContent = t("Nessun risultato");
  }
  search.oninput = () => {
    size = 50;
    draw();
  };
  draw();
  box.append(search, automatic, list);
  return box;
}
export function installLocale(show, close, changed) {
  onChange = changed;
  const open = () => {
    show("Lingua", languagePicker(close));
    document.querySelector(".localePicker input")?.focus();
  };
  document.getElementById("localeCode").onclick = open;
  function legal() {
    const hash = location.hash.slice(1);
    if (Object.hasOwn(sections, hash)) legalPage(hash, show);
  }
  addEventListener("hashchange", legal);
  document.getElementById("modal").addEventListener("close", () => {
    if (Object.hasOwn(sections, location.hash.slice(1)))
      history.replaceState(null, "", location.pathname + location.search);
  });
  addEventListener("popstate", () => {
    if (path() && path() !== active) {
      manual = true;
      apply(path());
    }
  });
  let queued = false;
  new MutationObserver(() => {
    if (queued || active === "it") return;
    queued = true;
    requestAnimationFrame(() => {
      queued = false;
      refresh();
    });
  }).observe(document.body, {
    subtree: true,
    childList: true,
    characterData: true,
    attributes: true,
    attributeFilter: attrs,
  });
  const shouldDetect = !manual && !local;
  apply(active);
  if (shouldDetect) auto();
  legal();
}

export const confirmUI = (text) => window.confirm(t(text));
