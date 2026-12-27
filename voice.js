import { confirmUI } from "./i18n/ui.js";
const locales = {
  it: "it-IT",
  en: "en-US",
  de: "de-DE",
  fr: "fr-FR",
  es: "es-ES",
};
const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
const synth = window.speechSynthesis;

export function installVoice({
  $,
  language,
  request,
  available,
  toast,
  origin,
}) {
  const button = $("voice"),
    status = $("voiceState"),
    skip = $("voiceSkip");
  let session, speaking, dictation;
  const lang = () => locales[language()] || language();
  function show(text) {
    $("voiceText").textContent = text;
    status.hidden = !text;
    skip.hidden = !speaking;
    button.setAttribute("aria-pressed", String(!!session));
    button.title = button.ariaLabel = session
      ? "Termina chat vocale"
      : "Avvia chat vocale";
  }
  function stop(message) {
    const old = session;
    session = null;
    old?.abort();
    dictation?.abort();
    dictation = null;
    if (speaking) {
      speaking = null;
      synth.cancel();
    }
    show("");
    if (message) toast(message);
  }
  function native(signal) {
    return new Promise((resolve, reject) => {
      const r = new Recognition();
      r.lang = lang();
      r.interimResults = true;
      const abort = () => r.abort();
      signal.addEventListener("abort", abort, { once: true });
      r.onresult = (e) => {
        if (signal.aborted) return;
        const text = e.results[0][0].transcript.trim();
        if (e.results[0].isFinal) {
          resolve(text);
          r.stop();
        } else show(text || "Ti ascolto…");
      };
      r.onerror = (e) => reject(Error(e.error));
      r.onend = () => {
        signal.removeEventListener("abort", abort);
        resolve("");
      };
      r.start();
    });
  }
  async function cloud(signal) {
    if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder)
      throw Error("unsupported");
    const stream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true },
    });
    let context, interval;
    const release = () => {
      clearInterval(interval);
      stream.getTracks().forEach((t) => t.stop());
      context?.close().catch(() => {});
    };
    let blob;
    try {
      signal.throwIfAborted();
      context = new AudioContext();
      await context.resume();
      signal.throwIfAborted();
      const analyser = context.createAnalyser();
      stream.getAudioTracks()[0].onended = () => {
        if (!signal.aborted) stop("Microfono disconnesso.");
      };
      context.createMediaStreamSource(stream).connect(analyser);
      const samples = new Float32Array(analyser.fftSize);
      const rec = new MediaRecorder(stream, { audioBitsPerSecond: 32000 });
      const chunks = [];
      let lastSound = 0,
        start = performance.now();
      show("Ti ascolto · trascrizione Cloudflare");
      blob = await new Promise((resolve, reject) => {
        rec.ondataavailable = (e) => chunks.push(e.data);
        rec.onerror = () => reject(Error("audio-capture"));
        rec.onstop = () =>
          resolve(lastSound ? new Blob(chunks, { type: rec.mimeType }) : null);
        const finish = () => {
          if (rec.state === "recording") rec.stop();
        };
        signal.addEventListener("abort", finish, { once: true });
        rec.start();
        interval = setInterval(() => {
          analyser.getFloatTimeDomainData(samples);
          const now = performance.now();
          if (samples.reduce((n, x) => n + x * x, 0) / samples.length > 0.00015)
            lastSound = now;
          if (now - start > 24000 || (lastSound && now - lastSound > 1200))
            finish();
        }, 80);
      });
    } finally {
      release();
    }
    signal.throwIfAborted();
    if (!blob) return "";
    if (blob.size > 420000) throw Error("too-long");
    show("Trascrivo…");
    const audio = await new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result.split(",")[1]);
      reader.onerror = reject;
      reader.readAsDataURL(blob);
    });
    const res = await fetch(origin + "/api/transcribe", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ audio, language: language() }),
      signal: AbortSignal.any([signal, AbortSignal.timeout(30000)]),
    });
    if (!res.ok) throw Error("transcription");
    return (await res.json()).text.trim();
  }
  async function speak(text, signal) {
    const plain = text
      .replace(/```[\s\S]*?```/g, " Codice in chat. ")
      .replace(/\[([^\]]+)\]\([^)]+\)/g, "$1")
      .replace(/[*#_`>]/g, " ")
      .replace(/\s+/g, " ")
      .trim();
    const parts = plain.match(/.{1,180}(?:[.!?] | |$)|.{1,180}/gu) || [];
    for (const part of parts) {
      if (signal.aborted) return;
      const u = new SpeechSynthesisUtterance(part);
      u.lang = lang();
      speaking = u;
      show("Orion sta parlando");
      const next = await new Promise((resolve, reject) => {
        const timeout = setTimeout(() => reject(Error("synthesis")), 45000);
        const end = (value) => {
          clearTimeout(timeout);
          resolve(value);
        };
        u.onend = () => end(true);
        u.onerror = () => {
          clearTimeout(timeout);
          reject(Error("synthesis"));
        };
        skip.onclick = () => {
          end(false);
          synth.cancel();
        };
        synth.speak(u);
      });
      if (speaking === u) speaking = null;
      if (!next) break;
    }
  }
  button.onclick = async () => {
    if (session) return stop();
    if (!available())
      return toast(
        "Apri Chat, termina l’invio e libera il campo del messaggio.",
      );
    if (!synth || !window.SpeechSynthesisUtterance)
      return toast("Sintesi vocale non disponibile nel browser.");
    stop();
    session = new AbortController();
    const { signal } = session;
    let fallback = !Recognition,
      empty = 0,
      consent = false;
    try {
      while (!signal.aborted) {
        show("Ti ascolto…");
        if (fallback && !consent) {
          consent = confirmUI(
            "La dettatura del browser non è disponibile. Inviare l’audio a Cloudflare per trascriverlo durante questa sessione?",
          );
          if (!consent) return stop();
        }
        let text;
        try {
          text = await (fallback ? cloud : native)(signal);
        } catch (e) {
          if (signal.aborted) return;
          if (e.message === "no-speech") text = "";
          else if (
            !fallback &&
            [
              "network",
              "service-not-allowed",
              "language-not-supported",
            ].includes(e.message)
          ) {
            fallback = true;
            continue;
          } else throw e;
        }
        if (signal.aborted) return;
        if (!text) {
          if (++empty >= 2) return stop("Chat vocale in pausa per silenzio.");
          continue;
        }
        empty = 0;
        if (
          /^(?:orion[, ]+)?(?:termina chat vocale|chiudi chat vocale|end voice chat)[.!]?$/i.test(
            text,
          )
        )
          return stop();
        if (!available()) return stop();
        show("Preparo la risposta…");
        const answer = await request(text);
        if (signal.aborted) return;
        if (!answer) return stop();
        await speak(answer, signal);
        await new Promise((resolve) => setTimeout(resolve, 300));
      }
    } catch (e) {
      if (!signal.aborted)
        stop(
          e.message === "synthesis"
            ? "Riproduzione non disponibile. La risposta è in chat."
            : e.message === "transcription"
              ? "Trascrizione non disponibile. Riprova."
              : "Verifica il microfono e le autorizzazioni del browser.",
        );
    }
  };
  if (Recognition) {
    $("mic").hidden = false;
    $("mic").onclick = () => {
      if (dictation || session) return stop();
      const r = (dictation = new Recognition());
      r.lang = lang();
      r.onstart = () => $("mic").classList.add("active");
      r.onend = () => {
        if (dictation === r) dictation = null;
        $("mic").classList.remove("active");
      };
      r.onerror = (e) => {
        if (e.error !== "aborted") toast("Dettatura non disponibile.");
      };
      r.onresult = (e) => {
        if (r === dictation) {
          $("cmdInput").value += " " + e.results[0][0].transcript;
          $("cmdInput").focus();
        }
      };
      r.start();
    };
  }
  show("");
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) stop();
  });
  window.addEventListener("pagehide", () => stop());
  document.addEventListener(
    "click",
    (e) => {
      if (e.target.closest("#sidebar,header,#mode,#attach,#btnSend,#cmdInput"))
        stop();
    },
    true,
  );
  return { stop };
}
