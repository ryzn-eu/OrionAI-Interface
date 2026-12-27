import { confirmUI, t } from "./i18n/ui.js";
import { plans, priceFor, trialEnd, euros, pack } from "./plans.js";
import { sandboxPolicy } from "./sandbox.js";
import {
  createElement,
  CodeXml,
  Cloud,
  Database,
  GitBranch as Github,
  MonitorSmartphone,
  ArrowUpRight,
  Check,
  LockKeyhole,
  Infinity as InfinityIcon,
  Terminal,
  Wallet,
  Plus,
  Sparkles,
  Layers,
  Zap,
  Play,
  Square,
  Undo2,
  RefreshCw,
  Download,
  Upload,
  ChevronRight,
} from "lucide";
const el = (tag, cls, text) => {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text != null) n.textContent = text;
  return n;
};
const icon = (s) => createElement(s);
function action(label, fn, symbol, cls) {
  const b = el("button", cls);
  if (symbol) b.append(icon(symbol));
  b.append(el("span", "", label));
  b.onclick = fn;
  return b;
}
function field(name, type = "text") {
  const e = el("input");
  e.type = type;
  e.placeholder = name;
  e.ariaLabel = name;
  e.autocomplete = "off";
  return e;
}
function select(label, entries) {
  const e = el("select");
  e.ariaLabel = label;
  for (const [k, v] of Object.entries(entries)) e.add(new Option(v, k));
  return e;
}
const amount = (n) => (n === null ? "∞" : String(n));
const challenge = "Accedi con Google per collegare il tuo account.";
const platforms = {
  desktop: "Desktop",
  android: "Android · web",
  ios: "iPhone · web",
};
const native = {
  linux: "Desktop Linux",
  nativeAndroid: "Android nativo",
  nativeIOS: "iOS nativo",
};
const names = { ...platforms, ...native };
const nativeKey = (k) => Object.hasOwn(native, k);
const trialText =
  "Tutti i piani sbloccati fino al 9 gennaio 2027 incluso. Nessun rinnovo automatico.";
export function install({ $, db, getUser, show, close, account, apiOrigin }) {
  let usage,
    cleanup,
    revision = 0;
  const modal = $("modal");
  function dispose() {
    revision++;
    cleanup?.();
    cleanup = null;
  }
  modal.addEventListener("close", () => {
    if (!modal.open && !$("codexPanel")) dispose();
  });
  function open(name, cls) {
    dispose();
    const root = el("section", cls);
    show(name, root);
    modal.scrollTop = 0;
    return root;
  }
  async function api(endpoint, data = {}, onStep, signal) {
    const bearer = await db.bearer();
    const r = await fetch(apiOrigin + "/api/" + endpoint, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...(endpoint === "desktop" && !["agent", "open"].includes(data.action)
          ? { "X-Orion-Control": "1" }
          : {}),
        ...(bearer ? { Authorization: "Bearer " + bearer } : {}),
      },
      body: JSON.stringify({
        ...data,
        language: document.documentElement.lang,
      }),
      signal: signal || AbortSignal.timeout(60000),
    });
    if (!r.ok) {
      const e = (await r.json().catch(() => ({}))).error;
      throw Error(
        r.status === 401
          ? challenge
          : e && e !== "Richiesta non completata"
            ? e
            : r.status === 429
              ? "Troppe richieste. Riprova tra un minuto."
              : "Servizio non disponibile. Riprova.",
      );
    }
    if (!r.headers.get("content-type")?.includes("ndjson")) return r.json();
    const reader = r.body.pipeThrough(new TextDecoderStream()).getReader();
    let pending = "",
      result;
    while (true) {
      const chunk = await reader.read();
      if (chunk.done) break;
      pending += chunk.value;
      const lines = pending.split("\n");
      pending = lines.pop();
      for (const line of lines) {
        if (!line) continue;
        const m = JSON.parse(line);
        if (m.error) throw Error(m.error);
        if (m.stage) onStep?.(m.stage);
        if (m.result) result = m.result;
      }
    }
    if (!result) throw Error("La sessione si è interrotta. Riprova.");
    return result;
  }
  async function refresh() {
    const uid = getUser()?.uid;
    const a = await api("usage");
    if (getUser()?.uid !== uid) return;
    usage = a;
    $("tier").textContent = a.trial
      ? "Prova gratuita"
      : plans[a.plan].name + " · " + a.remaining.credits;
    return a;
  }
  const errorText = (e) =>
    e.name === "AbortError" ? "Operazione interrotta." : e.message;
  function prices() {
    const root = open("Piani e crediti", "pricing");
    const version = revision;
    const headline = el("div", "planTop"),
      cards = el("div", "plans"),
      accountPanel = el("div", "accountPanel"),
      status = el("p", "accountStatus", "Verifico il piano…");
    const active = el("div", "balances");
    const quota = el("details", "quota");
    quota.append(
      el("summary", null, "Come funzionano i crediti?"),
      el(
        "p",
        null,
        "Flash 1 · Advance 2 · Pime 4 · Magicants 6 · Immagine 8 · Video 30 quando disponibile. Confronto costa tre volte il modello scelto. Infinity e OrionCodex hanno quote separate. Ogni incarico OrionCodex, prova con agente o apertura remota vale un utilizzo. I comandi manuali nella sessione sono inclusi. Le quote si rinnovano alle 00:00 di Roma. Per gli ospiti il conteggio è condiviso sulla rete. Restano i limiti tecnici del servizio.",
      ),
    );
    const extra = el("div", "extra");
    root.append(headline, active, cards, extra, quota, accountPanel, status);
    function paint(a) {
      const trial = a ? a.trial : Date.now() < trialEnd;
      headline.replaceChildren(
        el("b", "", trial ? "Prova gratuita" : "Il tuo spazio Orion"),
        el(
          "span",
          "",
          trial
            ? trialText
            : "Quote giornaliere · rinnovo a mezzanotte, ora di Roma",
        ),
      );
      active.replaceChildren();
      if (a)
        for (const [k, v] of [
          ["Piano", trial ? "Prova" : plans[a.plan].name],
          ["Crediti", amount(a.remaining.credits)],
          ["OrionCodex", amount(a.remaining.codex)],
          [
            "Infinity",
            amount(a.remaining.infinity) + (a.extra ? " + " + a.extra : ""),
          ],
        ]) {
          const meter = el("div");
          meter.append(el("small", null, k), el("strong", null, v));
          active.append(meter);
        }
      cards.replaceChildren();
      const desc = {
        free: "Per iniziare",
        premium: "Per scrivere e studiare",
        plus: "Per creare e programmare",
        enterprise: "Per progetti intensivi",
      };
      for (const [sku, p] of Object.entries(plans)) {
        const card = el("article", "plan " + sku);
        const title = el("h3");
        title.append(
          icon(
            { free: Zap, premium: Sparkles, plus: Layers, enterprise: Cloud }[
              sku
            ],
          ),
          p.name,
        );
        const price = el("div", "money", euros(priceFor(sku, a?.aura)));
        price.append(el("small", null, " / mese"));
        card.append(title, el("small", null, desc[sku]), price);
        const details = [
          p.credits + " crediti al giorno",
          p.infinity ? p.infinity + " Infinity al giorno" : "Chat e immagini",
          p.codex === null
            ? "OrionCodex illimitato"
            : p.codex
              ? p.codex + " usi OrionCodex al giorno"
              : "Senza OrionCodex",
        ];
        for (const item of details) {
          const row = el("div", "feature");
          row.append(
            icon(item === "Senza OrionCodex" ? LockKeyhole : Check),
            item,
          );
          card.append(row);
        }
        card.append(
          el(
            "div",
            "offer",
            {
              free: "Nessuna carta",
              premium: "Incluso in Aura Più",
              plus: "Aura Più · +5 € al mese",
              enterprise: "Include Plus · acquisto separato",
            }[sku],
          ),
        );
        const included = sku === "free" || (a?.aura && sku === "premium");
        card.append(
          action(
            included ? "Apri la chat" : "Vedi riepilogo",
            () => (included ? close() : checkout(sku, a)),
            null,
            sku === "plus" ? "primary" : "",
          ),
        );
        cards.append(card);
      }
      extra.replaceChildren(
        icon(InfinityIcon),
        el(
          "div",
          null,
          "Infinity a consumo · 10 richieste extra a " +
            euros(pack.price) +
            ". I pacchetti non scadono a mezzanotte.",
        ),
        action("Dettagli", () => checkout("pack", a), ChevronRight),
      );
      accountPanel.replaceChildren();
      const info = el("div");
      info.append(
        el("strong", null, "Aura Più"),
        el(
          "p",
          null,
          a?.aura
            ? "Licenza attiva fino al " +
                new Date(a.auraExpiry).toLocaleDateString(
                  document.documentElement.lang,
                )
            : "Usa la licenza Horizon associata alla stessa email verificata di Orion.",
        ),
      );
      accountPanel.append(info);
      if (!getUser())
        accountPanel.append(action("Accedi", account, ArrowUpRight));
      else {
        const issuer = select("Origine licenza", {
          "horizon-id-core": "Horizon ID",
          horizongls: "Horizon Global",
        });
        const code = field("ID licenza AURA-…", "password");
        const link = async (unlink) => {
          status.textContent = "Controllo la licenza…";
          try {
            await api("aura", {
              unlink,
              issuer: issuer.value,
              code: code.value.trim(),
            });
            if (revision === version) prices();
          } catch (e) {
            status.textContent = errorText(e);
          } finally {
            code.value = "";
          }
        };
        if (!a?.aura)
          accountPanel.append(
            issuer,
            code,
            action("Verifica", () => link(false), Check),
          );
        if (a?.auraLinked)
          accountPanel.append(action("Scollega", () => link(true)));
      }
    }
    paint(usage);
    refresh()
      .then((a) => {
        if (a && version === revision) {
          paint(a);
          status.textContent =
            "Prezzi indicativi. Pagamenti non attivi. Nessun addebito al termine della prova.";
        }
      })
      .catch(
        () =>
          (status.textContent =
            "Saldo non disponibile. Prezzi indicativi, pagamenti non attivi."),
      );
  }
  function checkout(sku, a) {
    const root = open(
      "Riepilogo · " + (sku === "pack" ? "Infinity" : plans[sku].name),
      "checkout",
    );
    const info = el(
      "p",
      null,
      "Questa è una simulazione. La conferma dei pagamenti tramite GitHub è disattivata. Non verrà effettuato alcun addebito.",
    );
    const total = el(
      "strong",
      "money",
      euros(priceFor(sku, a?.aura)) +
        (sku === "pack" ? " una tantum" : " al mese"),
    );
    root.append(total, info, el("p", null, "Da pagare oggi · 0 €"));
    if (!getUser())
      root.append(action("Accedi per salvare una bozza", account));
    else {
      const b = action(
        "Prepara bozza GitHub",
        async () => {
          b.disabled = true;
          try {
            const q = await api("checkout", { sku });
            total.textContent =
              euros(q.cents) + (sku === "pack" ? " una tantum" : " al mese");
            info.textContent =
              "Bozza privata " +
              q.id.slice(0, 8) +
              " · valida per 30 minuti. Nessun pagamento o cambio di piano.";
            b.textContent = "Bozza salvata";
            const copy = action("Copia riferimento privato", async () => {
              try {
                await navigator.clipboard.writeText(q.reference);
                copy.textContent = "Copiato";
              } catch {
                info.textContent =
                  "Appunti non disponibili. La bozza resta privata.";
              }
            });
            b.after(copy);
          } catch (e) {
            info.textContent = errorText(e);
            b.disabled = false;
          }
        },
        Github,
        "primary",
      );
      root.append(b);
    }
    root.append(action("Torna ai piani", prices));
  }
  function plugins() {
    const root = open("Plugin", "pluginHub");
    root.append(
      el(
        "p",
        null,
        "Scegli una connessione per il progetto. Ogni azione su file, dispositivi e pubblicazioni parte da un tuo comando.",
      ),
    );
    const list = el("div", "plugins");
    root.append(list);
    const add = (name, logo, state, desc, btn, fn) => {
      const card = el("article", "plugin"),
        h = el("h3");
      h.append(icon(logo), name);
      card.append(
        h,
        el("small", null, state),
        el("p", null, desc),
        action(btn, fn, ArrowUpRight),
      );
      list.append(card);
    };
    add(
      "GitHub",
      Github,
      usage?.github ? usage.github.repo : "Lettura pubblica",
      usage?.github
        ? "Apri il file autorizzato per il tuo account o importa una pagina pubblica."
        : "Importa un file HTML pubblico. Per i repository privati occorre collegare il tuo ID Orion.",
      "Importa",
      () => workspace("github"),
    );
    add(
      "Cloudflare",
      Cloud,
      "Worker Orion",
      "Prova una pagina in Chromium o pubblica il progetto con Magicants.",
      "Apri OrionCodex",
      () => workspace(),
    );
    add(
      "Firebase",
      Database,
      getUser() ? "Account collegato" : "Accesso richiesto",
      "Salva e riapri la bozza OrionCodex nel tuo account Orion.",
      getUser() ? "Apri archivio" : "Accedi",
      () => (getUser() ? workspace("firebase") : account()),
    );
    add(
      "Aura Più",
      Sparkles,
      usage?.aura ? "Licenza attiva" : "Licenze Horizon",
      "Verifica il tuo abbonamento per ottenere Premium incluso o Plus a prezzo ridotto.",
      "Verifica licenza",
      prices,
    );
    for (const [k, name] of Object.entries(native)) {
      const available = usage?.devices?.includes(k);
      add(
        name,
        MonitorSmartphone,
        available ? "Configurato" : "Da collegare",
        "Sessione dedicata WebDriver o Appium associata al tuo ID Orion.",
        available ? "Apri dispositivo" : "Come collegarlo",
        () => (available ? workspace(k) : deviceInfo(name)),
      );
    }
  }
  function deviceInfo(name) {
    const root = open(name, "checkout");
    root.append(
      el(
        "p",
        null,
        "Per usare un vero ambiente remoto serve una sessione dedicata. L’amministratore deve associare il dispositivo al tuo ID Orion nella configurazione protetta del Worker. Non inserire password o token nella chat.",
      ),
      el(
        "p",
        null,
        getUser()
          ? "ID Orion · " + getUser().uid
          : "Accedi per visualizzare il tuo ID Orion.",
      ),
      action("Torna ai plugin", plugins),
      action(
        "Prova invece il layout web",
        () => workspace(),
        MonitorSmartphone,
      ),
    );
  }
  function workspace(start) {
    dispose();
    close();
    const host = el("div");
    host.id = "codexPanel";
    const root = el("section", "codex");
    host.append(root);
    document.querySelector("main").append(host);
    $("codex").lastChild.textContent = "Orion Chat";
    const version = revision;
    const owner = getUser()?.uid || "guest",
      store = "orion.codex.v1." + owner;
    let project;
    try {
      project = JSON.parse(localStorage.getItem(store));
    } catch {}
    project = project || {
      id: crypto.randomUUID(),
      html: "",
      task: "",
      name: "Progetto web",
    };
    const left = el("div", "projectPanel"),
      stage = el("div", "stage"),
      bar = el("div", "bar"),
      tools = el("div", "bar");
    const prompt = el("textarea", "task"),
      editor = el("textarea", "source"),
      history = el("div", "operations");
    const device = select("Ambiente", {
      ...platforms,
      ...Object.fromEntries(
        (usage?.devices || []).filter(nativeKey).map((k) => [k, native[k]]),
      ),
    });
    if (innerWidth < 680) device.value = "ios";
    if (nativeKey(start) && usage?.devices?.includes(start))
      device.value = start;
    const frame = el("iframe"),
      screen = el("div", "screen"),
      shot = el("img", "remoteScreen");
    const notice = el(
      "p",
      "notice",
      "Il codice resta in questo browser finché non scegli di sincronizzarlo.",
    );
    notice.setAttribute("role", "status");
    history.setAttribute("aria-live", "polite");
    const name = field("Nome progetto");
    name.value = project.name;
    name.maxLength = 42;
    const previous = el("div", "bar"),
      link = el("a");
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    const framewrap = el("div", "framewrap");
    frame.title = "Anteprima OrionCodex";
    frame.setAttribute("sandbox", "allow-scripts");
    frame.referrerPolicy = "no-referrer";
    shot.alt = "Schermo remoto interattivo";
    shot.draggable = false;
    shot.tabIndex = 0;
    prompt.placeholder =
      "Descrivi l’app o una modifica. Per esempio, crea un gioco di memoria e controlla che funzioni su mobile.";
    prompt.ariaLabel = "Incarico OrionCodex";
    prompt.maxLength = 4000;
    prompt.value = project.task || "";
    editor.ariaLabel = "Sorgente HTML";
    editor.spellcheck = false;
    editor.maxLength = 65000;
    editor.value = project.html;
    const upload = field("Apri file HTML", "file");
    upload.accept = ".html,.htm";
    upload.hidden = true;
    let session = null,
      mode = "preview",
      working = false,
      controller,
      auto,
      activeDevice;
    let expanded = false,
      manual = false,
      polling = false;
    const expand = action("Apri desktop", () => layout(true));
    const shrink = action("Riduci", () => layout(false));
    expand.dataset.layout = shrink.dataset.layout = "true";
    function layout(opened) {
      expanded = opened;
      root.classList.toggle("split", opened);
      const parent = opened ? root : slot;
      if (parent.moveBefore && stage.isConnected)
        parent.moveBefore(stage, null);
      else parent.append(stage);
      expand.hidden = opened;
      screen.inert = !opened;
      requestAnimationFrame(fit);
    }
    function setManual(value) {
      manual = value;
      takeover.querySelector("span").textContent = value
        ? "Restituisci all’IA"
        : "Prendi il controllo";
      controls.classList.toggle("ai", !value);
      drive.disabled = value;
      shot.inert = !value;
      prompt.placeholder =
        session && !value
          ? "Descrivi cosa deve provare l’IA nell’app…"
          : "Chiedi a OrionCodex di creare o modificare un’app…";
    }
    let testing = false;
    const takeover = action("Prendi il controllo", async () => {
      if (working && !testing) return;
      if (testing && !manual && !nativeKey(activeDevice)) {
        try {
          await api("desktop", {
            device: activeDevice,
            ticket: session,
            action: "takeover",
          });
        } catch (e) {
          notice.textContent = errorText(e);
          return;
        }
      }
      setManual(!manual);
      notice.textContent = manual
        ? "Controllo manuale attivo."
        : "Controllo restituito all’IA.";
    });
    takeover.dataset.layout = "true";
    async function poll() {
      if (working || polling || !session || document.hidden) return;
      const ticket = session;
      polling = true;
      try {
        const r = await api(
          "desktop",
          { device: activeDevice, ticket, action: "refresh" },
          null,
          AbortSignal.timeout(12000),
        );
        if (ticket === session && !working) shot.src = r.image;
      } catch (e) {
        if (ticket === session) {
          clearInterval(auto);
          notice.textContent = errorText(e);
        }
      } finally {
        polling = false;
      }
    }
    function write() {
      if (owner !== (getUser()?.uid || "guest")) return;
      project.name = name.value.trim() || "Progetto web";
      project.task = prompt.value;
      project.html = editor.value;
      try {
        localStorage.setItem(store, JSON.stringify(project));
      } catch {
        notice.textContent = "Spazio esaurito. Esporta il file.";
      }
      if (project.url?.startsWith(apiOrigin + "/"))
        link.href = link.textContent = project.url;
      else {
        link.removeAttribute("href");
        link.textContent = "";
      }
      undo.disabled = !project.before;
      withdraw.hidden = !project.url;
    }
    const record = (text, live = false) => {
      const row = el("div", live ? "working" : "");
      if (live) row.append(icon(Zap));
      row.append(el("span", null, text));
      history.append(row);
      history.scrollTop = history.scrollHeight;
      return row;
    };
    function local() {
      if (!editor.value) {
        frame.srcdoc =
          '<!doctype html><body style="margin:0;min-height:100vh;display:grid;place-items:center;background:radial-gradient(ellipse at 50% 50%,#22203d,#0d0e18 72%);color:#e0e0fc;font:16px system-ui;text-align:center"><div><div style="font:46px monospace;color:#bbabff">&lt;/&gt;</div><h2 style="margin-bottom:6px">Anteprima del progetto</h2><p style="color:#acabcc;font-size:14px">Scrivi un incarico o importa un file HTML.</p></div>';
      } else
        frame.srcdoc =
          '<meta http-equiv="Content-Security-Policy" content="' +
          sandboxPolicy +
          '">' +
          editor.value;
    }
    function fit() {
      const [w, h] = {
        desktop: [1280, 800],
        android: [412, 915],
        ios: [390, 844],
      }[device.value] || [1280, 800];
      const ratio = Math.min(screen.clientWidth / w, screen.clientHeight / h);
      if (ratio > 0) {
        frame.style.width = w + "px";
        frame.style.height = h + "px";
        frame.style.transform = "scale(" + ratio + ")";
        framewrap.style.width = w * ratio + "px";
        framewrap.style.height = h * ratio + "px";
      }
    }
    const observer = new ResizeObserver(fit);
    observer.observe(screen);
    function view(next) {
      mode = next;
      stage.hidden = !expanded && !editor.value && next !== "remote";
      expand.hidden = expanded;
      controls.classList.toggle("ai", !manual);
      shot.inert = !manual;
      screen.inert = !expanded;
      framewrap.hidden = next !== "preview";
      editor.hidden = next !== "code";
      shot.hidden = next !== "remote";
      controls.hidden = next !== "remote";
      preview.setAttribute("aria-pressed", next === "preview");
      source.setAttribute("aria-pressed", next === "code");
      if (next === "preview") {
        local();
        requestAnimationFrame(fit);
      }
    }
    function replace(html) {
      project.before = editor.value;
      editor.value = html;
      write();
      view("preview");
    }
    const wrap = (fn) => async () => {
      if (working || version !== revision) return;
      if (polling) {
        working = true;
        while (polling) await new Promise((resolve) => setTimeout(resolve, 40));
        working = false;
        if (version !== revision) return;
      }
      working = true;
      controller = new AbortController();
      const signal = AbortSignal.any([
        controller.signal,
        AbortSignal.timeout(340000),
      ]);
      root.setAttribute("aria-busy", "true");
      stop.hidden = false;
      editor.readOnly = true;
      prompt.readOnly = true;
      for (const b of root.querySelectorAll("button,select"))
        if (b !== stop && !b.dataset.layout && !b.disabled) {
          b.disabled = true;
          b.dataset.pause = "1";
        }
      try {
        await fn(signal);
      } catch (e) {
        if (version === revision) notice.textContent = errorText(e);
      } finally {
        working = false;
        for (const b of root.querySelectorAll("[data-pause]")) {
          b.disabled = false;
          delete b.dataset.pause;
        }
        drive.disabled = manual;
        stop.hidden = true;
        editor.readOnly = false;
        prompt.readOnly = false;
        root.setAttribute("aria-busy", "false");
        undo.disabled = !project.before;
        history.querySelector(".working")?.remove();
      }
    };
    const stop = action("Interrompi", () => controller?.abort(), Square);
    stop.hidden = true;
    const download = action(
      "Esporta",
      () => {
        const a = el("a");
        a.href = URL.createObjectURL(
          new Blob([editor.value], { type: "text/html" }),
        );
        a.download = project.name + ".html";
        a.click();
        setTimeout(() => URL.revokeObjectURL(a.href), 3000);
      },
      Download,
    );
    const undo = action(
      "Annulla",
      () => {
        if (project.before) replace(project.before);
      },
      Undo2,
    );
    const preview = action(
      "Anteprima",
      () => {
        disconnect();
        view("preview");
      },
      Play,
    );
    const source = action(
      "Codice",
      () => {
        disconnect();
        layout(true);
        view("code");
      },
      CodeXml,
    );
    const run = action(
      "Invia",
      wrap(async (signal) => {
        if (!prompt.value.trim())
          throw Error("Descrivi prima cosa vuoi realizzare.");
        if (session && !manual && !drive.hidden) {
          await testApp(signal);
          prompt.value = "";
          write();
          return;
        }
        disconnect();
        write();
        record(prompt.value.trim()).className = "request";
        const labels = {
          Codice: "Scrivo il codice",
          Test: "Verifico desktop e due formati mobili",
          Correzione: "Correggo e riprovo",
        };
        let task = record("Avvio OrionCodex…", true);
        const done = () => {
          task.className = "";
          task.textContent = "✓ " + task.textContent.replace(/…$/, "");
        };
        notice.textContent =
          "Incarico in corso. Puoi interromperlo in qualsiasi momento.";
        const r = await api(
          "codex",
          { task: prompt.value, html: editor.value, activity: true },
          (step) => {
            done();
            task = record((labels[step] || step) + "…", true);
          },
          signal,
        );
        if (revision !== version) return;
        done();
        if (!r.html) throw Error("Nessun file HTML ricevuto.");
        replace(r.html);

        if (!r.tests?.length)
          record("Test cloud non disponibili. Verifica l’anteprima locale.");
        for (const t of r.tests || [])
          record(
            names[t.device] +
              " · " +
              (t.errors.length
                ? t.errors.join(" · ")
                : "✓ Layout e avvio verificati"),
          );
        project.log = Array.from(history.children, (x) => x.textContent);
        notice.textContent = r.repaired
          ? "Ho corretto il codice e ripetuto i controlli."
          : "Anteprima pronta. Puoi chiedere altre modifiche.";
        prompt.value = "";
        write();
        refresh().catch(() => {});
      }),
      Terminal,
      "primary",
    );
    function disconnect() {
      clearInterval(auto);
      const ticket = session,
        device = activeDevice;
      session = null;
      setManual(false);
      activeDevice = null;
      shot.removeAttribute("src");
      if (ticket)
        api("desktop", { device, ticket, action: "close" }).catch(() => {});
    }
    async function control(cmd, fields = {}, signal) {
      const what = device.value;
      if (cmd === "open") {
        disconnect();
        if (!editor.value && !nativeKey(what))
          throw Error("Crea o importa prima una pagina.");
        notice.textContent = "Apro il dispositivo remoto…";
      }
      if (cmd !== "open" && !session) return;
      const result = await api(
        "desktop",
        {
          action: cmd,
          activity: cmd === "agent",
          device: what,
          ticket: session,
          ...fields,
          ...(cmd === "open" && (!nativeKey(what) || what === "linux")
            ? { html: editor.value }
            : {}),
        },
        (image) => {
          if (
            version === revision &&
            !manual &&
            image.startsWith("data:image/jpeg;base64,")
          )
            shot.src = image;
        },
        signal,
      );
      if (revision !== version) return;
      session = result.ticket || "linked";
      activeDevice = what;
      shot.src = result.image;
      drive.hidden = nativeKey(what) && !result.testable;
      takeover.hidden = drive.hidden;
      if (result.steps) {
        for (const s of result.steps) record(s);
        project.log = Array.from(history.children, (x) => x.textContent).slice(
          -16,
        );
        write();
      }
      view("remote");
      if (cmd === "agent" && !manual && result.proposal && nativeKey(what)) {
        const { label, nonce } = result.proposal;
        if (
          !confirmUI(
            t("OrionCodex propone di premere «") +
              label +
              "» " +
              t("su") +
              " " +
              names[what] +
              ". " +
              t("Confermi questo singolo clic?"),
          )
        ) {
          notice.textContent = "Azione annullata. Nessun clic inviato.";
          return;
        }
        return control("approve", { nonce, confirm: true }, signal);
      }
      if (cmd === "open") {
        setManual(!result.testable && nativeKey(what));
        auto = setInterval(poll, 1600);
      }
      notice.textContent =
        "Sessione remota attiva. Non inserire password o dati sensibili.";
    }
    shot.onclick = (e) => {
      if (!manual || !expanded) return;
      const rect = shot.getBoundingClientRect();
      wrap((signal) =>
        control(
          "tap",
          {
            x: (e.clientX - rect.x) / rect.width,
            y: (e.clientY - rect.y) / rect.height,
          },
          signal,
        ),
      )();
    };
    const remote = action(
      "Avvia cloud",
      wrap((signal) => control("open", {}, signal)),
      MonitorSmartphone,
    );
    const controls = el("div", "bar controls"),
      typing = field("Testo da inviare");
    typing.maxLength = 300;
    const send = action(
      "Invia",
      wrap(async (signal) => {
        if (typing.value) {
          await control("type", { text: typing.value }, signal);
          typing.value = "";
        } else await control("key", { key: "Enter" }, signal);
      }),
    );
    typing.onkeydown = (e) => {
      if (e.key === "Enter") send.click();
    };
    const drive = action("Test con agente", wrap(testApp), Terminal);
    async function testApp(signal) {
      const goal = prompt.value.trim();
      if (!goal)
        throw Error(
          "Scrivi nel campo incarico cosa vuoi provare, ad esempio premi +1 e verifica il contatore.",
        );
      notice.textContent = nativeKey(device.value)
        ? "Cerco un comando autorizzato per la prova…"
        : "OrionCodex sta provando i comandi nella pagina…";
      record(goal).className = "request";
      testing = true;
      try {
        await control("agent", { goal }, signal);
      } finally {
        testing = false;
      }
    }
    controls.append(
      takeover,
      drive,
      typing,
      send,
      ...["Enter", "Backspace", "Tab"].map((k, i) =>
        action(
          ["↵", "⌫", "Tab"][i],
          wrap((signal) => control("key", { key: k }, signal)),
        ),
      ),
      ...["↑", "↓"].map((v, i) =>
        action(
          v,
          wrap((signal) => control("scroll", { up: !i }, signal)),
        ),
      ),
      action(
        "Aggiorna",
        wrap((signal) => control("refresh", {}, signal)),
        RefreshCw,
      ),
      action("Esci", () => {
        disconnect();
        view("preview");
        notice.textContent = "Controllo remoto terminato.";
      }),
    );
    const publish = action(
      "Pubblica",
      wrap(async (signal) => {
        if (!getUser()) throw Error(challenge);
        if (!/<html[ >]/i.test(editor.value))
          throw Error("Inserisci un documento HTML completo.");
        if (
          !confirmUI(
            "Pubblicare questa pagina sul web? Chiunque abbia il link potrà aprirla.",
          )
        )
          return;
        const r = await api(
          "publish",
          {
            project: project.id,
            username: getUser().displayName?.split(" ")[0],
            name: project.name,
            html: editor.value,
          },
          null,
          signal,
        );
        project.url = r.url;
        write();
        notice.textContent = "Pagina pubblicata.";
      }),
      Cloud,
    );
    const withdraw = action(
      "Ritira",
      wrap(async (signal) => {
        if (!confirmUI("Ritirare la pagina pubblica?")) return;
        await api(
          "publish",
          { project: project.id, remove: true },
          null,
          signal,
        );
        delete project.url;
        write();
        notice.textContent = "Pubblicazione ritirata.";
      }),
    );
    const imports = el("details", "quota");
    imports.append(el("summary", null, "GitHub e file locali"));
    const url = field(
      "https://github.com/utente/repo/blob/main/index.html",
      "url",
    );
    imports.append(
      url,
      action(
        "Importa HTML",
        wrap(async (signal) => {
          const match = url.value
            .trim()
            .match(
              /^https:\/\/github\.com\/([\w.-]+)\/([\w.-]+)\/blob\/([\w.-]+)\/([\w./-]+\.html?)$/i,
            );
          if (!match || match.slice(1).some((v) => v.includes("..")))
            throw Error("Inserisci l’URL GitHub di un file HTML pubblico.");
          const r = await fetch(
            "https://raw.githubusercontent.com/" + match.slice(1).join("/"),
            {
              signal,
              credentials: "omit",
              redirect: "error",
              referrerPolicy: "no-referrer",
            },
          );
          if (!r.ok || Number(r.headers.get("content-length")) > 100000)
            throw Error("File troppo grande o non disponibile.");
          const text = await r.text();
          if (text.length > 65000 || !/<html[ >]/i.test(text))
            throw Error(
              "Serve una pagina HTML completa entro 65.000 caratteri.",
            );
          disconnect();
          replace(text);
          notice.textContent =
            "Importato da GitHub. Anteprima isolata, senza accesso alla rete.";
        }),
        Github,
      ),
      action("File HTML", () => upload.click(), Upload),
      upload,
    );
    upload.onchange = async () => {
      const file = upload.files[0];
      upload.value = "";
      if (!file) return;
      if (file.size > 65000) {
        notice.textContent = "Dimensione massima 65 kB.";
        return;
      }
      disconnect();
      replace(await file.text());
    };
    const repository = usage?.github;
    if (repository) {
      let sha;
      const dest =
        repository.repo + " / " + repository.branch + " / " + repository.path;
      imports.append(
        el("small", null, dest),
        action(
          "Apri file collegato",
          wrap(async (signal) => {
            const data = await api("github", { action: "read" }, null, signal);
            disconnect();
            replace(data.html);
            sha = data.sha;
            notice.textContent = "Aperto " + dest;
          }),
          Github,
        ),
      );
      if (repository.write)
        imports.append(
          action(
            "Salva su GitHub",
            wrap(async (signal) => {
              if (!sha) throw Error("Apri prima il file collegato.");
              if (
                !confirmUI(
                  t("Confermi un commit che sostituisce il contenuto di") +
                    " " +
                    dest +
                    "?",
                )
              )
                return;
              const result = await api(
                "github",
                { action: "commit", html: editor.value, sha, confirm: true },
                null,
                signal,
              );
              sha = result.sha;
              notice.textContent = "Commit salvato · " + sha.slice(0, 8);
            }),
            Upload,
          ),
        );
    }
    imports.open = start === "github";
    const archive = el("details", "quota");
    archive.append(
      el("summary", null, "Archivio Firebase"),
      el("small", null, "Una bozza privata per account."),
    );
    archive.open = start === "firebase";
    const sync = async (save) => {
      if (!getUser()) throw Error(challenge);
      if (save) {
        if (
          !confirmUI(
            "Salvare il codice e il nome nel tuo account sostituendo la bozza precedente?",
          )
        )
          return;
        await db.save(owner, "codexDraft", {
          html: editor.value,
          name: name.value,
        });
        notice.textContent = "Bozza salvata in Firebase.";
      } else {
        const data = await db.codexDraft(owner);
        if (typeof data?.html !== "string" || data.html.length > 65000)
          throw Error("Nessuna bozza disponibile.");
        name.value = String(data.name || "Progetto web");
        disconnect();
        replace(data.html);
        notice.textContent = "Bozza recuperata.";
      }
    };
    archive.append(
      action(
        "Salva",
        wrap(() => sync(true)),
        Database,
      ),
      action(
        "Riapri",
        wrap(() => sync(false)),
        Download,
      ),
    );
    tools.append(run, stop);
    previous.append(undo, download);
    editor.oninput = prompt.oninput = name.oninput = write;
    device.onchange = () => {
      disconnect();
      view("preview");
      notice.textContent = nativeKey(device.value)
        ? "Premi Avvia cloud per aprire il dispositivo."
        : "Formato web simulato. Premi Avvia cloud per interagire con Chromium su Cloudflare.";
    };
    const slot = el("div", "desktopSlot"),
      composer = el("div", "codexComposer");
    const options = el("details", "projectOptions");
    options.append(
      el("summary", null, "File e progetto"),
      name,
      imports,
      archive,
      previous,
    );
    const heading = el("div", "codexHeading");
    heading.append(icon(CodeXml), el("h2", null, "Cosa creiamo?"));
    const env = el("div", "bar");
    env.append(device, remote);
    composer.append(env, prompt, tools);
    tools.prepend(options);
    prompt.placeholder = "Chiedi a OrionCodex di creare o modificare un’app…";
    prompt.onkeydown = (e) => {
      if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
        e.preventDefault();
        run.click();
      }
    };
    left.append(heading, history, slot, notice, composer);
    bar.append(preview, source, shrink);
    framewrap.append(frame);
    screen.append(framewrap, editor, shot);
    const publishing = el("div", "bar publishBar");
    publishing.append(publish, withdraw, link);
    stage.append(bar, screen, expand, controls, publishing);
    root.append(left);
    layout(false);
    if (start === "github" || start === "firebase") options.open = true;
    for (const line of project.log || []) record(line);
    write();
    view("preview");
    cleanup = () => {
      host.remove();
      $("codex").lastChild.textContent = "OrionCodex";
      observer.disconnect();
      controller?.abort();
      disconnect();
    };
  }
  $("prices").onclick = $("trial").onclick = prices;
  $("codex").onclick = () => {
    close();
    if ($("codexPanel")) dispose();
    else workspace();
  };
  for (const id of ["new", "fresh", "history", "pick", "builder", "account"])
    $(id).addEventListener(
      "click",
      () => {
        if ($("codexPanel")) dispose();
      },
      true,
    );
  $("plugins").onclick = plugins;
  function route() {
    const view = location.hash.slice(1);
    if (view === "prezzi") prices();
    if (view === "codexk" || view === "orioncodex") workspace();
    if (view === "plugin") plugins();
  }
  window.addEventListener("hashchange", route);
  modal.addEventListener("close", () => {
    if (
      !modal.open &&
      ["#prezzi", "#codexk", "#plugin"].includes(location.hash)
    )
      window.history.replaceState(
        null,
        "",
        location.pathname + location.search,
      );
  });
  let initial = true;
  return {
    refresh,
    reset() {
      if (initial) {
        initial = false;
        setTimeout(route, 0);
      }
      usage = null;
      if ($("codexPanel")) dispose();
      refresh().catch(() => {});
    },
  };
}
