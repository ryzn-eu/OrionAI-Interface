import { active, installLocale, confirmUI } from "./i18n/ui.js";
import { installVoice } from "./voice.js";
import { install } from "./workspace.js";
import { context, conversation } from "./models.js";
import {
  createIcons,
  Blocks,
  Sparkles,
  createElement,
  PanelLeft,
  SquarePen,
  Search,
  Images,
  NotebookPen,
  MessagesSquare,
  Settings2,
  UserRound,
  ChevronUp,
  ChevronDown,
  Download,
  ArrowUpRight,
  RefreshCw,
  Paperclip,
  SlidersHorizontal,
  Combine,
  Mic,
  ArrowUp,
  X,
  Zap,
  Infinity as InfinityIcon,
  Orbit,
  Layers,
  WandSparkles,
  CircleCheck,
  CodeXml,
  Image,
  Video,
  PenLine,
  Trash2,
  Copy,
  MessageSquare,
  Square,
  FolderOpen,
  AudioLines,
  Monitor,
  MessageCircle,
  Check,
  Pin,
  Plus,
} from "lucide";
import { profiles, mediaModels, markdown } from "./client.js";
import * as db from "./backend.js";
const $ = (id) => document.getElementById(id);
const node = (tag, text, cls) => {
  const e = document.createElement(tag);
  if (text != null) e.textContent = text;
  if (cls) e.className = cls;
  return e;
};
const button = (text, action, symbol, title) => {
  const b = node("button");
  if (symbol) b.append(createElement(symbol));
  if (text) b.append(node("span", text, "cut"));
  if (title) {
    b.title = title;
    b.setAttribute("aria-label", title);
  }
  b.onclick = action;
  return b;
};
const icons = {
  CodeXml,
  Blocks,
  Sparkles,
  Layers,
  PanelLeft,
  SquarePen,
  Search,
  Images,
  NotebookPen,
  MessagesSquare,
  Settings2,
  UserRound,
  ChevronUp,
  ChevronDown,
  Download,
  ArrowUpRight,
  RefreshCw,
  Paperclip,
  SlidersHorizontal,
  Combine,
  Mic,
  AudioLines,
  ArrowUp,
  X,
};
createIcons({ icons });
const form = $("cmdInput"),
  panel = $("panel"),
  modal = $("modal");
let shortcut = "",
  publishing = false,
  user = null,
  ready = false,
  state = { chats: [], tasks: [], notes: "" },
  current = null,
  job = null,
  attachment = null,
  assets = [];
const pref = (key, defaultValue) =>
  localStorage.getItem("orion." + key) || defaultValue;
const remember = (key, value) => localStorage.setItem("orion." + key, value);
let key = Object.hasOwn(profiles, pref("key", "")) ? pref("key") : "fast",
  mode = "chat",
  debate = false,
  language = active,
  server = false;
const modes = {
  chat: ["Chat", MessageCircle, "testo e codice"],
  image: ["Immagine", Image, "Crea immagini da una descrizione"],
  video: ["Video", Video, "Crea video da una descrizione"],
};
const styles = {
  infinity: [InfinityIcon, "#f1bc72", "Verifica in tre fasi"],
  fast: [Zap, "#63ddfe", "Risposte rapide"],
  smart: [Layers, "#8ba2ff", "Testi e documenti"],
  advance: [Orbit, "#cd91ff", "Analisi approfondite"],
  mostro: [WandSparkles, "#ffb879", "Codice e design"],
};
const templates = [
  [
    "app",
    CodeXml,
    "Crea app",
    "Progetta una dashboard per monitorare le spese mensili.",
    "mostro",
    "chat",
  ],
  [
    "image",
    Image,
    "Genera un’immagine",
    "Una città sospesa tra le nuvole, in stile rétro futurista.",
    "smart",
    "image",
  ],
  [
    "write",
    PenLine,
    "Scrivi un testo",
    "Trasforma i miei appunti in una presentazione convincente.",
    "smart",
    "chat",
  ],
  [
    "video",
    Video,
    "Crea un video",
    "Una camera sorvola un lago alpino al tramonto.",
    "fast",
    "video",
  ],
  [
    "analyze",
    Orbit,
    "Analizza un problema",
    "Confronta due strategie e valuta costi, rischi e benefici.",
    "advance",
    "chat",
  ],
  [
    "plan",
    Zap,
    "Organizza la giornata",
    "Crea un piano realistico partendo da queste priorità.",
    "fast",
    "chat",
  ],
].map(([id, icon, title, example, model, mode]) => ({
  id,
  icon,
  title,
  example,
  model,
  mode,
}));
const shortcutById = new Map(templates.map((item) => [item.id, item]));
const id = () => crypto.randomUUID();
let toastId;
function toast(text) {
  $("toast").hidden = false;
  $("toast").textContent = text;
  clearTimeout(toastId);
  toastId = setTimeout(() => ($("toast").hidden = true), 5200);
}
function show(title, ...parts) {
  $("modalTitle").textContent = title;
  panel.replaceChildren(...parts);
  if (!modal.open) modal.showModal();
}
function close() {
  modal.close();
  document.body.classList.remove("expanded");
}
$("close").onclick = close;
modal.onclose = () => {
  if (!modal.open) panel.replaceChildren();
};
modal.onclick = (e) => {
  if (e.target === modal && e.clientX < modal.getBoundingClientRect().left)
    close();
};
$("menu").onclick = () => {
  document.body.classList.remove("folded");
  document.body.classList.add("expanded");
};
$("collapse").onclick = () => {
  document.body.classList.remove("expanded");
  if (innerWidth > 870) document.body.classList.add("folded");
};
$("shade").onclick = close;
function commit(field, chat, removed) {
  if (!ready) return;
  if (user)
    db.save(user.uid, field, chat || state[field], removed).catch(() =>
      toast("Salvataggio cloud non riuscito. Esporta la chat prima di uscire."),
    );
  else
    try {
      db.local(state);
    } catch {
      toast("Spazio locale esaurito. Esporta la chat.");
    }
}
function fileView(container, asset) {
  const e = node(asset.kind === "video" ? "video" : "img");
  e.src = asset.url;
  e.controls = true;
  e.alt = asset.prompt;
  const a = node("a", "Scarica");
  a.href = asset.url;
  a.download =
    "Orion-" + asset.id + "." + asset.blob.type.split("/")[1].split(";")[0];
  container.append(e, a);
}
async function initialize(account) {
  voiceChat.stop();
  if (modal.open) close();
  job?.abort();
  ready = false;
  user = account;
  tools.reset();
  current = null;
  attachment = null;
  form.value = "";
  for (const a of assets) URL.revokeObjectURL(a.url);
  assets = [];
  state = { chats: [], tasks: [], notes: "" };
  $("who").translate = !user;
  $("who").textContent =
    user?.displayName || user?.email || "Accedi con Google";
  newChat();
  const uid = user?.uid;
  try {
    const loaded = uid ? await db.load(uid) : db.guest();
    if (uid !== user?.uid) return;
    state = { ...state, ...loaded };
    ready = true;
    historyList();
  } catch {
    toast("Sincronizzazione non disponibile. Riprova dalle impostazioni.");
  }
  try {
    const list = await db.media("get", uid || "guest");
    if (uid !== user?.uid) return;
    assets = list.map((a) => ({ ...a, url: URL.createObjectURL(a.blob) }));
    if (current) render();
  } catch {
    toast("Galleria locale non disponibile.");
  }
}
function update() {
  const selected = shortcutById.get(shortcut);
  const dev = shortcut === "app";
  $("mark").replaceChildren(createElement(styles[key][0]));
  $("mark").style.color = styles[key][1];
  $("modelName").textContent = mediaModels[mode]
    ? modes[mode][0]
    : profiles[key].label;
  $("mode").replaceChildren(
    createElement(modes[mode][1]),
    node("span", modes[mode][0]),
    createElement(ChevronDown),
  );
  $("debate").hidden = dev;
  $("debate").disabled = mode !== "chat" || key === "infinity";
  $("debate").setAttribute(
    "aria-pressed",
    String((debate || key === "infinity") && mode === "chat"),
  );
  $("voice").hidden = mode !== "chat";
  $("attach").hidden = !!mediaModels[mode];
  $("attachment").hidden = !attachment;
  if (attachment)
    $("attachment").replaceChildren(
      button(
        attachment.name,
        () => {
          attachment = null;
          update();
        },
        X,
      ),
    );
  form.placeholder = dev
    ? "Descrivi l’app che vuoi creare…"
    : {
        image: "Descrivi il soggetto, la luce e lo stile…",
        video: "Descrivi la scena e il movimento della camera…",
      }[mode] || "Chiedi qualcosa a Orion…";
  for (const b of $("cards").children)
    b.setAttribute(
      "aria-pressed",
      String(b.dataset.key === key && !mediaModels[mode]),
    );
  const sendButton = $("btnSend");
  sendButton.replaceChildren(
    createElement(job ? Square : selected?.icon || ArrowUp),
  );
  sendButton.dataset.shortcut = job ? "" : shortcut;
  sendButton.title = job ? "Interrompi" : selected?.title || "Invia";
  sendButton.setAttribute("aria-label", job ? "Interrompi" : "Invia");
  for (const entry of document.querySelectorAll("#prompts button,#builder"))
    entry.setAttribute(
      "aria-pressed",
      String(entry.dataset.shortcut === shortcut),
    );
}
function choose(k, m = "chat", intent = mediaModels[m] ? m : "") {
  shortcut = intent;
  key = k;
  mode = m;
  if (mediaModels[m]) attachment = null;
  if (!intent) remember("key", key);
  close();
  update();
}
for (const [k, p] of Object.entries(profiles)) {
  const [symbol, color, sub] = styles[k],
    b = button("", () => choose(k), symbol);
  b.dataset.key = k;
  b.style.setProperty("--c", color);
  b.append(node("b", p.label), node("small", sub), createElement(CircleCheck));
  $("cards").append(b);
}
let offset = 0;
function activateShortcut(id) {
  const entry = shortcutById.get(id);
  if (!entry || job) return;
  choose(entry.model, entry.mode, id);
  form.focus();
}
function suggestions() {
  $("prompts").replaceChildren();
  for (const { id, icon, title, example } of templates.slice(
    offset,
    offset + 3,
  )) {
    const b = button("", () => activateShortcut(id));
    b.dataset.shortcut = id;
    b.setAttribute("aria-pressed", String(id === shortcut));
    const label = node("b", null, "row");
    label.append(createElement(icon), title);
    b.append(label, node("span", example));
    $("prompts").append(b);
  }
}
$("refresh").onclick = () => {
  offset = offset ? 0 : 3;
  suggestions();
};
suggestions();
function option(label, desc, symbol, action) {
  const b = button("", action, symbol),
    info = node("div", null, "stack");
  info.append(node("b", label), node("small", desc));
  b.append(info);
  return b;
}
const descriptions = {
  infinity:
    "Esamina il problema, verifica la soluzione e prepara una sintesi motivata.",
  fast: "Risponde in poche parole alle domande di tutti i giorni.",
  smart: "Scrive, rivede e riassume testi e documenti.",
  advance: "Analizza problemi complessi e confronta le soluzioni.",
  mostro: "Crea app web, progetta interfacce e corregge il codice.",
};
function models() {
  show(
    "Modelli Orion",
    ...Object.entries(profiles).map(([k, p]) =>
      option(p.label, descriptions[k], styles[k][0], () => choose(k)),
    ),
    node(
      "p",
      "Confronto prepara una proposta, la rivede e sintetizza la risposta in tre richieste.",
    ),
  );
}
$("pick").onclick = models;
$("mode").onclick = () =>
  show(
    "Scegli uno strumento",
    ...Object.entries(modes).map(([m, [label, icon, desc]]) =>
      option(label, desc, icon, () => choose(key, m)),
    ),
  );
$("debate").onclick = () => {
  debate = !debate;
  update();
  if (debate) toast("Confronto attivo · tre richieste per ogni messaggio.");
};
function account() {
  const b = button(user ? "Esci" : "Accedi con Google", async () => {
    try {
      if (user) await db.logout();
      else await db.login();
      close();
    } catch {
      b.textContent = "Accesso non riuscito · Riprova";
    }
  });
  b.className = "primary";
  show(
    user ? "Account" : "Accesso Orion",
    node(
      "p",
      user
        ? user.email
        : "In modalità ospite le chat restano nel browser. Accedi per sincronizzare chat, note e attività con Firebase. I dati ospite restano separati.",
    ),
    b,
  );
}
$("account").onclick = account;
function policyLinks() {
  const links = $("policies").cloneNode(true);
  links.removeAttribute("id");
  links.className = "policies";
  return links;
}
function settings() {
  const lang = button("Lingua", () => $("localeCode").click(), Settings2);
  lang.append(node("strong", language.toUpperCase()));
  show(
    "Impostazioni",
    policyLinks(),
    lang,
    button("Account e sincronizzazione", account, UserRound),
    ...(localStorage.getItem("magicants.v1." + (user?.uid || "guest"))
      ? [button("Progetti HTML precedenti", () => studio(), CodeXml)]
      : []),
    node(
      "p",
      user
        ? "Archivio Firebase · " + (ready ? "connesso" : "non sincronizzato")
        : "Archivio locale · Ospite",
    ),
    node(
      "p",
      "I messaggi, le revisioni e il contenuto degli allegati vengono salvati nella cronologia. I media restano nel browser.",
    ),
  );
  if (!ready)
    panel.append(button("Riprova sincronizzazione", () => initialize(user)));
}
function newChat() {
  if (shortcut) mode = "chat";
  shortcut = "";
  close();
  current = null;
  $("conversation").hidden = true;
  $("home").hidden = false;
  $("dock").append($("composer"));
  $("messages").replaceChildren();
  $("share").disabled = true;
  form.value = "";
  form.style.height = "";
  attachment = null;
  historyList();
  update();
}
$("new").onclick = $("fresh").onclick = newChat;
function openChat(s) {
  const previous = shortcut;
  const entry = shortcutById.get(s.shortcut ?? (s.dev ? "app" : ""));
  shortcut = entry?.id || "";
  if (entry) {
    key =
      s.shortcutModel && Object.hasOwn(profiles, s.shortcutModel)
        ? s.shortcutModel
        : entry.model;
    mode = entry.mode;
  } else if (previous) mode = "chat";
  // Older DEV threads contained an artificial opening turn.
  if (s.dev && s.messages[0]?.time === "DEV" && s.messages[0].sender === "ai")
    s.messages.shift();
  close();
  current = s;
  $("home").hidden = true;
  $("conversation").hidden = false;
  $("chatDock").append($("composer"));
  $("share").disabled = false;
  form.value = "";
  attachment = null;
  update();
  historyList();
  render();
}
function historyList() {
  const box = $("history");
  box.replaceChildren();
  for (const s of [...state.chats].sort(
    (a, b) => Number(!!b.pin) - Number(!!a.pin),
  )) {
    const row = node("div", null, "row");
    const b = button(s.title, () => openChat(s), s.pin ? Pin : MessageSquare);
    if (s === current) b.className = "active";
    row.append(
      b,
      button("···", () => manage(s), null, "Gestisci chat"),
    );
    box.append(row);
  }
  if (!box.children.length)
    box.append(node("p", "Le tue chat appariranno qui."));
}
function manage(s) {
  const name = node("input");
  name.value = s.title;
  name.maxLength = 80;
  function save() {
    historyList();
    commit("chats", s);
    close();
  }
  show(
    "Gestisci chat",
    name,
    button(
      "Rinomina",
      () => {
        s.title = name.value.trim() || s.title;
        save();
      },
      PenLine,
    ),
    button(
      s.pin ? "Rimuovi da fissate" : "Fissa in alto",
      () => {
        s.pin = !s.pin;
        save();
      },
      Pin,
    ),
    button("Esporta Markdown", () => download(s), Download),
    button(
      "Elimina chat",
      () => {
        if (!confirmUI("Eliminare questa conversazione?")) return;
        if (s === current) newChat();
        state.chats = state.chats.filter((c) => c !== s);
        commit("chats", null, s.id);
        historyList();
        close();
      },
      Trash2,
    ),
  );
}
function download(s) {
  if (!s) return;
  const url = URL.createObjectURL(
    new Blob(
      [
        "# " +
          s.title +
          "\n" +
          s.messages
            .map((m) => "\n## " + displayName(m) + "\n\n" + m.text + "\n")
            .join(""),
      ],
      { type: "text/markdown" },
    ),
  );
  const a = node("a");
  a.href = url;
  a.download = "Orion-" + s.id + ".md";
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 5000);
}
$("share").onclick = () => download(current);
function search() {
  const input = node("input"),
    results = node("div", null, "stack");
  input.placeholder = "Titolo o messaggio…";
  input.oninput = () => {
    results.replaceChildren();
    const q = input.value.toLowerCase();
    for (const s of state.chats)
      if (
        [s.title, ...s.messages.map((m) => m.text)].some((t) =>
          t.toLowerCase().includes(q),
        )
      )
        results.append(
          Object.assign(
            button(s.title, () => openChat(s), MessageSquare),
            { translate: false },
          ),
        );
    if (!results.children.length)
      results.textContent = "Nessuna conversazione trovata.";
  };
  input.oninput();
  show("Cerca nelle chat", input, results);
  input.focus();
}
document.addEventListener("keydown", (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
    e.preventDefault();
    newChat();
    form.focus();
  }
  if (e.key === "Escape" && !modal.open) close();
});
function workspace() {
  const notes = node("textarea"),
    todo = node("input"),
    list = node("div", null, "stack");
  notes.value = state.notes;
  notes.placeholder = "Appunti di progetto…";
  todo.placeholder = "Aggiungi attività…";
  const tasks = structuredClone(state.tasks);
  function draw() {
    list.replaceChildren();
    tasks.forEach((t, i) => {
      const r = node("label", null, "row"),
        c = node("input");
      c.type = "checkbox";
      c.checked = t.done;
      c.onchange = () => (t.done = c.checked);
      r.append(
        c,
        node("span", t.text),
        button(
          "",
          () => {
            tasks.splice(i, 1);
            draw();
          },
          Trash2,
          "Elimina attività",
        ),
      );
      list.append(r);
    });
  }
  function add() {
    if (todo.value.trim()) tasks.push({ text: todo.value.trim(), done: false });
    todo.value = "";
    draw();
  }
  todo.onkeydown = (e) => {
    if (e.key === "Enter") add();
  };
  const row = node("div", null, "row");
  row.append(todo, button("", add, Plus, "Aggiungi"));
  const save = button(
    "Salva area di lavoro",
    () => {
      if (!ready) return;
      add();
      state.notes = notes.value;
      state.tasks = tasks;
      commit("notes");
      commit("tasks");
      close();
    },
    Check,
  );
  save.className = "primary";
  draw();
  show("Area di lavoro", notes, node("h2", "Attività"), row, list, save);
}
function gallery() {
  show(
    "Galleria",
    node(
      "p",
      assets.length
        ? "File conservati su questo dispositivo."
        : "Qui troverai le immagini e i video creati su questo dispositivo.",
    ),
    button("Crea immagine", () => choose(key, "image"), Image),
    button("Crea video", () => choose(key, "video"), Video),
  );
  for (const a of [...assets].reverse()) {
    const box = node("div");
    fileView(box, a);
    box.append(
      node("p", a.prompt),
      button(
        "Elimina",
        async () => {
          if (!confirmUI("Eliminare il file dal dispositivo?")) return;
          await db.media("delete", (user?.uid || "guest") + ":" + a.id);
          URL.revokeObjectURL(a.url);
          assets = assets.filter((x) => x !== a);
          gallery();
          if (current) render();
        },
        Trash2,
      ),
    );
    panel.append(box);
  }
}
async function forum() {
  if (!user) return account();
  const input = node("textarea"),
    posts = node("div", null, "stack");
  input.placeholder = "Messaggio pubblico…";
  input.maxLength = 3000;
  const send = button("Pubblica nel forum", async () => {
    if (!input.value.trim()) return;
    send.disabled = true;
    try {
      await db.publish(input.value.trim());
      if (input.isConnected) forum();
    } catch {
      send.disabled = false;
      posts.textContent = "Pubblicazione non riuscita.";
    }
  });
  show(
    "Forum globale",
    node("p", "Il tuo nome e il messaggio saranno visibili agli altri utenti."),
    input,
    send,
    posts,
  );
  try {
    posts.translate = false;
    for (const p of await db.forum())
      posts.append(node("b", p.author + " · " + p.date), node("p", p.content));
  } catch {
    posts.textContent = "Forum non disponibile.";
  }
}
for (const b of document.querySelectorAll("[data-panel]"))
  b.onclick = { search, workspace, gallery, forum, models, settings }[
    b.dataset.panel
  ];
const copy = async (text) => {
  try {
    await navigator.clipboard.writeText(text);
    toast("Copiato");
  } catch {
    toast("Copia non disponibile. Seleziona il testo.");
  }
};
let activity = null;
function activityRow(steps, active) {
  const list = node("div", null, "activity");
  for (const step of Object.values(steps || {}))
    list.append(node("div", step, "done"));
  if (active) {
    const line = node("div", null, "working");
    line.setAttribute("role", "status");
    line.append(createElement(Zap), node("span", active));
    list.append(line);
  }
  return list;
}
function render() {
  const box = $("messages");
  box.replaceChildren();
  for (const m of current.messages) {
    const row = node(
      "article",
      null,
      "message " + (m.sender === "user" ? "user" : "ai"),
    );
    row.dir = "auto";
    if (m.sender === "user") row.textContent = m.text;
    else {
      const body = node("div");
      const source =
        (m.appSource ?? current.dev) &&
        m.text.match(
          /```(?:tsx|jsx|typescript|javascript|js|ts)?[ \t]*\r?\n([\s\S]*?)```/i,
        );
      const project =
        source &&
        /function\s+App\s*\(/.test(source[1]) &&
        !/^\s*(?:import|export)\s/m.test(source[1]);
      body.innerHTML = markdown(
        project ? m.text.replace(source[0], "") : m.text,
      );
      if (m.steps) row.append(activityRow(m.steps));
      row.append(node("div", displayName(m) + " · " + m.time, "meta"), body);
      if (project) row.append(projectCard(current, source[1]));
      for (const pre of body.querySelectorAll("pre"))
        pre.before(button("Copia codice", () => copy(pre.textContent), Copy));
      if (m.media) {
        const a = assets.find((x) => x.id === m.media);
        if (a) fileView(row, a);
        else row.append(node("small", "File non disponibile sul dispositivo."));
      }
      for (const [i, d] of Object.values(m.discussion || {}).entries()) {
        const details = node("details"),
          content = node("div");
        content.innerHTML = markdown(d.text);
        details.append(node("summary", i ? "Revisione" : "Proposta"), content);
        row.append(details);
      }
      row.append(button("Copia", () => copy(m.text), Copy));
    }
    if (m.failed)
      row.append(
        node("p", "Richiesta non completata."),
        button(
          "Riprova",
          () => {
            form.value = m.text;
            form.focus();
          },
          RefreshCw,
        ),
      );
    box.append(row);
    if (m.failed && m.steps) box.append(activityRow(m.steps));
  }
  if (activity?.chat === current)
    box.append(activityRow(activity.steps, activity.active));
  requestAnimationFrame(
    () => ($("conversation").scrollTop = $("conversation").scrollHeight),
  );
}
$("attach").onclick = () => $("file").click();
$("file").onchange = async (e) => {
  const f = e.target.files[0];
  e.target.value = "";
  if (!f) return;
  if (
    f.size > 80000 ||
    !/[.](txt|md|js|ts|jsx|tsx|json|html|py|rb|c|h|java|cpp|swift|css|csv|sql|xml|go|rs|yml|yaml|kt)$/i.test(
      f.name,
    )
  )
    return toast("Scegli un file di testo o codice fino a 80 kB.");
  attachment = { name: f.name, text: await f.text() };
  update();
};
form.oninput = () => {
  form.style.height = "auto";
  form.style.height = form.scrollHeight + "px";
};
form.onkeydown = (e) => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
    e.preventDefault();
    if (!job) send();
  }
};
$("btnSend").onclick = () => (job ? job.abort() : send());
const apiOrigin =
  location.hostname === "orion-ai.it"
    ? "https://orionai-interface.dev-ryzn.workers.dev"
    : location.origin;
const voiceChat = installVoice({
  $,
  origin: apiOrigin,
  language: () => language,
  toast,
  available: () =>
    ready &&
    !job &&
    mode === "chat" &&
    !attachment &&
    !form.value.trim() &&
    !modal.open &&
    !$("codexPanel"),
  request: (text) => {
    form.value = text;
    return send(true);
  },
});
function displayName(m) {
  if (!m.media) return m.modelType;
  return /wan|video/i.test(m.modelType) ? "Orion Video" : "Orion Immagini";
}
async function remote(input) {
  const response = await fetch(apiOrigin + "/api/generate", {
    method: "POST",
    headers: {
      ...(user ? { Authorization: "Bearer " + (await db.bearer()) } : {}),
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      ...input,
      history:
        input.mode === "video"
          ? [{ sender: "user", text: input.history.at(-1).text }]
          : context(
              input.history,
              input.mode === "image" ? 12000 : profiles[input.key].context,
            ).map((m) => ({
              sender: m.role === "user" ? "user" : "ai",
              text: m.content,
            })),
    }),
    signal: input.signal,
  });
  if (response.headers.get("content-type")?.includes("application/x-ndjson")) {
    const reader = response.body
      .pipeThrough(new TextDecoderStream())
      .getReader();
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
        const event = JSON.parse(line);
        if (event.error) throw Error(event.error);
        if (event.stage) input.progress(event.stage);
        if (event.result) result = event.result;
      }
    }
    if (!result) throw Error("Confronto interrotto. Riprova.");
    return result;
  }
  if (!response.ok && [429, 403, 503].includes(response.status)) {
    const message = (await response.json().catch(() => ({}))).error;
    throw Error(
      message && message !== "Richiesta non completata"
        ? message
        : "Limite del servizio raggiunto. Riprova tra un minuto.",
    );
  }
  if (response.status === 401)
    throw Error("Accedi a Orion per usare questa funzione.");
  if (!response.ok)
    throw Error(
      "API Orion · " +
        response.status +
        ". Servizio temporaneamente non disponibile.",
    );
  if (
    !mediaModels[input.mode] ||
    response.headers.get("content-type")?.includes("application/json")
  )
    return response.json();
  return {
    blob: await response.blob(),
    text: "Creazione completata",
    scene: decodeURIComponent(response.headers.get("X-Orion-Scene") || ""),
  };
}
async function send(voice = false) {
  if (!voice) voiceChat.stop();
  if (!ready)
    return toast(
      "Archivio in caricamento. Se il problema persiste, riprova nelle impostazioni.",
    );
  const raw = form.value.trim(),
    text =
      raw +
      (attachment
        ? "\n\nAllegato " + attachment.name + ":\n" + attachment.text
        : "");
  if (!raw || job) return;
  if (/\b(?:hf_|gsk_|sk-)[a-zA-Z0-9_-]{18,}/.test(text))
    return toast("Rimuovi le chiavi dal messaggio o dal file.");
  const media = !!mediaModels[mode];
  if (text.length > (media ? 2400 : profiles[key].context))
    return toast(
      "Testo troppo lungo per questo modello. Riduci il testo o cambia modello.",
    );
  const now = () =>
    new Date().toLocaleTimeString(language, {
      hour: "2-digit",
      minute: "2-digit",
    });
  let chat = current;
  if (!chat) {
    chat = {
      id: "sess_" + id(),
      date: new Date().toLocaleDateString(language),
      title: raw.slice(0, 55),
      messages: [],
    };
    state.chats.unshift(chat);
  }
  const human = {
    text,
    time: now(),
    sender: "user",
    modelType: "Tu",
    mediaPrompt: media,
  };
  chat.shortcut = shortcut;
  chat.shortcutModel = key;
  const building = shortcut === "app";
  if (building && !chat.project) chat.project = id();
  chat.messages.push(human);
  commit("chats", chat);
  openChat(chat);
  const label = $("modelName").textContent,
    kind = mode,
    owner = user?.uid || "guest";
  job = new AbortController();
  const signal = AbortSignal.any([
    job.signal,
    AbortSignal.timeout(media ? 600000 : 360000),
  ]);
  const stages = {
    Analisi: ["Analizzo obiettivi e vincoli…", "Analisi completata"],
    Verifica: ["Verifico ipotesi e passaggi…", "Verifica completata"],
    Sintesi: ["Preparo la sintesi…", "Sintesi completata"],
    "1/3 · Proposta": ["Preparo una prima proposta…", "Proposta preparata"],
    "2/3 · Revisione": ["Controllo la proposta…", "Revisione completata"],
    "3/3 · Sintesi": [
      "Integro le correzioni nella risposta…",
      "Sintesi completata",
    ],
  };
  const steps = [];
  const coding =
    building ||
    (key === "mostro" &&
      /\b(app|html|codice|sito|gioco|script|pagina)\b/i.test(text));
  const task =
    kind === "image"
      ? ["Interpreto la descrizione dell’immagine…", "Immagine generata"]
      : kind === "video"
        ? ["Genero il video…", "Video generato"]
        : coding
          ? ["Preparo il codice…", "Risposta preparata"]
          : ["Preparo la risposta…", "Risposta preparata"];
  activity = { chat, steps, active: task[0], done: task[1] };
  const progress = (stage) => {
    const pair = stages[stage];
    if (!pair) return;
    if (activity.stage) steps.push(activity.done);
    Object.assign(activity, { stage, active: pair[0], done: pair[1] });
    if (current === chat) render();
  };
  if (current === chat) render();
  update();
  try {
    const history = [
      ...conversation(chat.messages.slice(0, -1)).slice(-79),
      { sender: "user", text },
    ];
    const input = {
      key,
      mode: kind,
      voice,
      language,
      history,
      shortcut: chat.shortcut,
      debate: !building && kind === "chat" && debate,
      activity: true,
      signal,
      progress,
    };
    if (history.length > 1) steps.push("Contesto della chat incluso");
    if (current === chat) render();
    const reply = await remote(input);
    signal.throwIfAborted();
    if (!state.chats.includes(chat)) return;
    if (!reply.text?.trim()) throw Error("Risposta vuota. Riprova.");
    const m = {
      sender: "ai",
      modelType: label,
      text: reply.text,
      time: now(),
      appSource: building,
    };
    if (media && !reply.blob) {
      human.mediaPrompt = false;
      m.modelType = "Orion";
    }
    if (reply.scene) m.scene = reply.scene;
    if (reply.discussion) m.discussion = reply.discussion;
    if (reply.blob) {
      const asset = { id: id(), kind, blob: reply.blob, prompt: text };
      m.media = asset.id;
      assets.push({ ...asset, url: URL.createObjectURL(asset.blob) });
      try {
        await db.media("put", owner + ":" + asset.id, asset);
      } catch {
        toast("Spazio insufficiente. Scarica subito il file.");
      }
    }
    if (!state.chats.includes(chat)) return;
    steps.push(media && !reply.blob ? "Risposta preparata" : activity.done);
    m.steps = steps;
    chat.messages.push(m);
    if (voice && current === chat) return m.text;
  } catch (e) {
    human.failed = true;
    if (steps.length) human.steps = steps;
    if (current === chat && !form.value) form.value = text;
    toast(
      signal.aborted
        ? "Richiesta interrotta o tempo esaurito."
        : e instanceof TypeError
          ? "Impossibile raggiungere il provider."
          : e.message,
    );
  } finally {
    activity = null;
    job = null;
    tools.refresh().catch(() => {});
    update();
    if (state.chats.includes(chat)) {
      commit("chats", chat);
      if (current === chat) render();
    }
  }
}
const tools = install({
  $,
  db,
  getUser: () => user,
  show,
  close,
  account,
  apiOrigin,
});
newChat();
db.observe(initialize);
installLocale(show, close, (next) => {
  if (language !== next) voiceChat.stop();
  language = next;
});
fetch(apiOrigin + "/api/health")
  .then((r) => (r.ok ? r.json() : null))
  .then((info) => {
    publishing = !!info?.publishing;
    server = !!info?.inference;
    update();
  })
  .catch(() => {});

$("builder").onclick = () => activateShortcut("app");
let hostReady;
function loadHost() {
  if (!hostReady)
    hostReady = new Promise((resolve, reject) => {
      const script = document.createElement("script");
      script.src = "/dist/host.js";
      script.onload = () => resolve(window.MagicantsHost);
      script.onerror = () => {
        hostReady = null;
        reject(Error("Runtime non disponibile."));
      };
      document.head.append(script);
    });
  return hostReady;
}
function projectCard(chat, source) {
  const card = node("section", null, "devProject"),
    bar = node("div", null, "devBar"),
    frame = node("iframe"),
    code = node("pre", source),
    status = node("small"),
    link = node("a");
  code.hidden = true;
  frame.title = "Anteprima React";
  frame.hidden = true;
  link.target = "_blank";
  link.rel = "noopener noreferrer";
  function refreshLink() {
    link.hidden = !chat.appUrl;
    if (/^https:\/\//.test(chat.appUrl || "")) {
      link.href = chat.appUrl;
      link.textContent = "Apri app ↗";
    }
    withdraw.hidden = !chat.appUrl;
  }
  async function publish(remove) {
    if (!user) return toast("Accedi con Google per pubblicare.");
    if (!publishing) return toast("Cloudflare non disponibile.");
    if (
      !confirmUI(
        remove
          ? "Ritirare l’app e cancellare i dati dei visitatori?"
          : "Pubblicare questa versione e il suo codice su un link pubblico?",
      )
    )
      return;
    const owner = user.uid;
    publishButton.disabled = withdraw.disabled = true;
    status.textContent = remove ? "Ritiro…" : "Pubblicazione…";
    try {
      const response = await fetch(apiOrigin + "/api/publish", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: "Bearer " + (await db.bearer()),
        },
        body: JSON.stringify({
          project: chat.project,
          name: chat.title,
          username: user.displayName?.split(" ")[0],
          source,
          remove,
        }),
      });
      if (!response.ok)
        throw Error("Operazione non riuscita · " + response.status);
      const result = await response.json();
      if (user?.uid !== owner || !state.chats.includes(chat)) return;
      chat.appUrl = result.url || "";
      commit("chats", chat);
      render();
    } catch (e) {
      status.textContent = e.message;
    } finally {
      publishButton.disabled = withdraw.disabled = false;
    }
  }
  const publishButton = button("Pubblica", () => publish(false), ArrowUpRight),
    withdraw = button("Ritira", () => publish(true));
  bar.append(
    button(
      "Anteprima",
      async () => {
        code.hidden = true;
        if (!frame.hidden) {
          frame.hidden = true;
          return;
        }
        frame.hidden = false;
        try {
          if (!frame.srcdoc) await (await loadHost()).mount(frame, source);
          status.textContent = "Anteprima locale · dati temporanei";
        } catch (e) {
          frame.hidden = true;
          status.textContent = "Errore di compilazione · " + e.message;
        }
      },
      CodeXml,
    ),
    button("Codice", () => {
      frame.hidden = true;
      code.hidden = !code.hidden;
    }),
    button("Copia TSX", () => copy(source), Copy),
    publishButton,
    withdraw,
    link,
  );
  refreshLink();
  card.append(
    node("strong", "React · Rust / Wasm · Cloudflare SQLite"),
    bar,
    status,
    frame,
    code,
  );
  return card;
}
window.addEventListener("message", (e) => {
  if (e.origin !== "null" || e.data?.kind !== "error") return;
  for (const frame of document.querySelectorAll(".devProject iframe"))
    if (frame.contentWindow === e.source)
      frame.previousElementSibling.textContent =
        "Errore nell’app · " + String(e.data.message).slice(0, 200);
});

function studio(seed = "") {
  choose("mostro");
  const storage = "magicants.v1." + (user?.uid || "guest");
  const projects = JSON.parse(localStorage.getItem(storage) || "[]");
  let item;
  const layout = node("div", null, "atelier"),
    tools = node("div", null, "stack"),
    stage = node("div", null, "stack");
  const list = node("select"),
    brief = node("textarea"),
    editor = node("textarea"),
    frame = node("iframe"),
    status = node("p"),
    link = node("a"),
    tabs = node("div", null, "tabs");
  list.ariaLabel = "Progetti locali";
  brief.placeholder = "Descrivi l’app o chiedi una modifica…";
  brief.maxLength = 4000;
  editor.ariaLabel = "Codice HTML";
  editor.spellcheck = false;
  frame.title = "Anteprima isolata";
  frame.setAttribute("sandbox", "allow-scripts");
  frame.referrerPolicy = "no-referrer";
  link.target = "_blank";
  link.rel = "noopener noreferrer";
  const auto = node("input"),
    label = node("label", "Pubblica automaticamente dopo la generazione");
  auto.type = "checkbox";
  auto.disabled = !publishing || !user;
  label.prepend(auto);
  function save() {
    if (!projects.includes(item)) projects.unshift(item);
    try {
      localStorage.setItem(storage, JSON.stringify(projects));
    } catch {
      status.textContent = "Spazio esaurito. Scarica subito il file.";
    }
    menu();
  }
  function menu() {
    list.replaceChildren(
      new Option("+ Nuovo progetto", ""),
      ...projects.map((p) => new Option(p.name, p.id)),
    );
    list.value = item.id;
    if (list.selectedIndex < 0) list.selectedIndex = 0;
    link.textContent = "";
    link.removeAttribute("href");
    if (
      typeof item.url === "string" &&
      item.url.startsWith(apiOrigin + "/") &&
      /^\/[a-z0-9-]+\/[a-z0-9-]+\/[a-f0-9]{32}$/.test(
        item.url.slice(apiOrigin.length),
      )
    ) {
      link.href = item.url;
      link.textContent = item.url;
    }
    withdraw.hidden = !item.url;
  }
  function preview() {
    editor.hidden = true;
    frame.hidden = false;
    frame.srcdoc =
      `<!doctype html><meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:; media-src data: blob:; font-src data:; form-action 'none'; base-uri 'none'">` +
      (editor.value ||
        '<body style="background:#101325;color:white;text-align:center;padding:15vh 6%;font:16px system-ui"><div style="font-size:45px;color:#bf9bff">✦</div><h2>La tua app prende forma qui</h2>Descrivi il progetto oppure apri Codice e incolla il tuo HTML.');
  }
  function load(p) {
    item = p || {
      id: crypto.randomUUID(),
      name: "App " + (projects.length + 1),
      html: "",
    };
    auto.checked = false;
    editor.value = item.html;
    brief.value = "";
    status.textContent = "";
    menu();
    preview();
  }
  list.onchange = () => load(projects.find((p) => p.id === list.value));
  function change(html) {
    item.before = item.html;
    item.html = editor.value = html;
    save();
    preview();
  }
  function busy(value) {
    for (const el of layout.querySelectorAll("button,select,textarea"))
      el.disabled = value;
  }
  async function publish(remove = false) {
    if (!publishing || !user)
      throw Error(
        publishing
          ? "Accedi con Google per pubblicare."
          : "Cloudflare non configurato sul server.",
      );
    if (!remove && !/<html[ >]/i.test(editor.value))
      throw Error("Inserisci un documento HTML completo.");
    status.textContent = remove
      ? "Ritiro in corso…"
      : "Pubblicazione su Cloudflare…";
    const r = await fetch(apiOrigin + "/api/publish", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: "Bearer " + (await db.bearer()),
      },
      body: JSON.stringify({
        project: item.id,
        name: item.name,
        username: user.displayName?.split(" ")[0],
        html: editor.value,
        remove,
      }),
    });
    if (!r.ok)
      throw Error(
        r.status === 403
          ? "Account non abilitato alla pubblicazione."
          : "Errore di pubblicazione · " + r.status,
      );
    item.url = (await r.json()).url || "";
    status.textContent = remove
      ? "App ritirata."
      : "App pubblicata. L’indirizzo può richiedere qualche minuto.";
    save();
  }
  const run = (fn) => async () => {
    busy(true);
    try {
      await fn();
    } catch (e) {
      status.textContent = e.message;
    } finally {
      busy(false);
    }
  };
  const build = button(
    "Genera con Magicants",
    run(async () => {
      if (!brief.value.trim()) throw Error("Descrivi prima cosa vuoi creare.");
      const task = brief.value.trim();
      const input = {
        key: "mostro",
        mode: "chat",
        language,
        debate: false,
        signal: AbortSignal.timeout(360000),
        progress: () => {},
        history: [
          {
            sender: "user",
            text:
              "Restituisci solo un documento HTML completo da <!doctype html> a </html> con CSS e JS inline, responsive, interattivo, accessibile, senza dipendenze, rete o credenziali. Usa localStorage solo con fallback in memoria per sandbox. Mantieni il comportamento esistente salvo modifiche richieste. Richiesta: " +
              task +
              "\nHTML corrente:\n" +
              editor.value,
          },
        ],
      };
      status.textContent = "Magicants sta scrivendo l’app…";
      const answer = await remote(input);
      const html = answer.text.match(
        /(?:<!doctype html>\s*)?<html\b[\s\S]*<\/html>/i,
      )?.[0];
      if (!html)
        throw Error("Documento incompleto. Prova a semplificare la richiesta.");
      if (!item.html) item.name = task.slice(0, 42);
      change(html);
      brief.value = "";
      sessionStorage.removeItem(storage + ".brief");
      status.textContent =
        "Anteprima pronta · progetto salvato in questo browser.";
      if (auto.checked) await publish();
    }),
    WandSparkles,
  );
  build.className = "primary";
  const withdraw = button(
    "Ritira dal web",
    run(async () => {
      if (confirmUI("Ritirare questa app pubblica?")) await publish(true);
    }),
  );
  editor.oninput = () => {
    item.html = editor.value;
    save();
  };
  tabs.append(
    button("Anteprima", preview),
    button("Codice", () => {
      frame.hidden = true;
      editor.hidden = false;
    }),
    button("Mobile", () => {
      preview();
      frame.classList.toggle("narrow");
    }),
    button("Versione precedente", () => {
      if (item.before != null) change(item.before);
    }),
    button(
      "HTML",
      () => {
        const a = node("a");
        a.href = URL.createObjectURL(
          new Blob([editor.value], { type: "text/html" }),
        );
        a.download = "index.html";
        a.click();
        setTimeout(() => URL.revokeObjectURL(a.href), 5000);
      },
      Download,
    ),
  );
  tools.append(
    node("b", "Progetti su questo dispositivo"),
    list,
    brief,
    build,
    label,
    button(
      "Pubblica su Cloudflare",
      run(() => publish()),
      ArrowUpRight,
    ),
    withdraw,
    link,
    status,
  );
  stage.append(tabs, frame, editor);
  layout.append(tools, stage);
  show("Magicants Studio", layout);
  load(seed ? null : projects[0]);
  brief.value = seed || sessionStorage.getItem(storage + ".brief") || "";
}
