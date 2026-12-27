import { transform } from "sucrase";
const safe = (s) => s.replace(/<\/script/gi, "<\\/script");
export async function mount(frame, source, value = null) {
  const compiled = transform(source, {
    transforms: ["typescript", "jsx"],
    production: true,
  }).code;
  const response = await fetch("/dist/runtime.js");
  if (!response.ok) throw Error("Runtime React non disponibile.");
  const runtime = await response.text();
  frame.setAttribute("sandbox", "allow-scripts");
  frame.referrerPolicy = "no-referrer";
  frame.srcdoc = `<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
  <meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline' 'wasm-unsafe-eval'; style-src 'unsafe-inline'; img-src data: blob:; base-uri 'none'; form-action 'none'">
  <style>*{box-sizing:border-box}body{margin:0;font:16px system-ui}input,button,select{font:inherit}</style><div id="root"></div>
  <script>onerror=m=>parent.postMessage({kind:"error",message:String(m)},"*");<\/script>
  <script>${safe(runtime)}<\/script>
  <script>(()=>{const {React,Rust,useCloudState}=Orion;
  const {useState,useEffect,useRef,useMemo,useCallback,useReducer}=React;
  ${safe(compiled)}
  Orion.mount(App,${JSON.stringify(value).replaceAll("<", "\\u003c")});})();<\/script>`;
}

async function launch() {
  const frame = document.querySelector("iframe"),
    state = document.querySelector("output");
  const key = "magicants:" + location.pathname;
  let visitor = localStorage.getItem(key);
  if (!visitor) {
    visitor = crypto.randomUUID();
    localStorage.setItem(key, visitor);
  }
  async function request(value) {
    const res = await fetch(location.pathname + "/data", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ visitor, value }),
    });
    if (!res.ok) throw Error("Sincronizzazione non riuscita");
    return (await res.json()).value;
  }
  const value = await request();
  let timer,
    pending = Promise.resolve();
  window.addEventListener("message", (e) => {
    if (e.source !== frame.contentWindow || e.origin !== "null") return;
    if (e.data?.kind === "error") {
      state.textContent = "Errore nell’app";
      return;
    }
    if (e.data?.kind !== "save") return;
    state.textContent = "Salvataggio…";
    clearTimeout(timer);
    timer = setTimeout(() => {
      pending = pending
        .then(() => request(e.data.value))
        .then(() => (state.textContent = "Salvato su Cloudflare"))
        .catch(() => (state.textContent = "Salvataggio non riuscito"));
    }, 350);
  });
  const source = JSON.parse(document.getElementById("project").textContent);
  await mount(frame, source, value);
  state.textContent = "Cloudflare · dati privati di questo browser";
}
if (document.getElementById("project"))
  launch().catch(
    () =>
      (document.querySelector("output").textContent =
        "Impossibile aprire l’app. Riprova."),
  );
