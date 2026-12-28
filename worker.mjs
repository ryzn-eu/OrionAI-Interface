import { locale, routeLocale, languageInstruction } from "./i18n/locale.js";
import countries from "./i18n/countries.json" with { type: "json" };
import { translate } from "./i18n/translate.mjs";
import { shortcutGuide } from "./shortcut-guides.mjs";
import { shell } from "./magicants/project.mjs";
import { orionReference } from "./orion-history.js";
import { exchange } from "./github.mjs";
import { accountRequest, fulfill, permit, resolveAccount } from "./billing.mjs";
import { buildProject, remoteAction } from "./codexk.mjs";
export { AccountLedger } from "./ledger.mjs";
import { identify } from "./identity.mjs";
import { profiles, converse, mediaModels } from "./models.js";
import { textToVideo } from "@huggingface/inference";
const reply = (status, data = { error: "Richiesta non completata" }) =>
  Response.json(data, { status, headers: { "Cache-Control": "no-store" } });
const slug = (s, fallback) =>
  String(s || "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .slice(0, 42)
    .replace(/^-|-$/g, "") || fallback;
export class PublishedApp {
  constructor(ctx) {
    this.sql = ctx.storage.sql;
    this.sql.exec(
      "CREATE TABLE IF NOT EXISTS visitors (visitor TEXT PRIMARY KEY, payload TEXT NOT NULL)",
    );
    this.sql.exec(
      "CREATE TABLE IF NOT EXISTS app (id INTEGER PRIMARY KEY, path TEXT, html TEXT)",
    );
  }
  async fetch(req) {
    const path = new URL(req.url).pathname;
    const html = req.method === "PUT" ? await req.text() : null;
    const data = req.method === "POST" ? await req.json() : null;
    const row = this.sql.exec("SELECT * FROM app WHERE id=1").toArray()[0];
    if (req.method === "DELETE") {
      this.sql.exec("UPDATE app SET html=NULL");
      this.sql.exec("DELETE FROM visitors");
      return reply(200, { url: "" });
    }
    if (html !== null) {
      const stable = row?.path || path;
      this.sql.exec("INSERT OR REPLACE INTO app VALUES(1,?,?)", stable, html);
      return reply(200, { url: new URL(req.url).origin + stable });
    }
    if (!row?.html) return reply(404);
    if (row.html.startsWith("react:")) {
      if (req.method === "GET" && path === row.path)
        return shell(row.html.slice(6));
      if (req.method !== "POST" || path !== row.path + "/data")
        return reply(404);
      if (
        typeof data?.visitor !== "string" ||
        !/^([a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12})$/.test(
          data.visitor,
        )
      )
        return reply(400);
      const old = this.sql
        .exec("SELECT payload FROM visitors WHERE visitor=?", data.visitor)
        .toArray()[0];
      if (!Object.hasOwn(data, "value"))
        return reply(200, { value: old ? JSON.parse(old.payload) : null });
      const json = JSON.stringify(data.value);
      if (new TextEncoder().encode(json).length > 65536) return reply(413);
      if (
        !old &&
        this.sql.exec("SELECT count(*) AS n FROM visitors").toArray()[0].n >=
          1000
      )
        return reply(507);
      this.sql.exec(
        "INSERT OR REPLACE INTO visitors VALUES(?,?)",
        data.visitor,
        json,
      );
      return reply(200, { saved: true });
    }
    if (path !== row.path || req.method !== "GET") return reply(404);
    return new Response(row.html, {
      headers: {
        "Content-Type": "text/html; charset=utf-8",
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
        "Content-Security-Policy":
          "sandbox allow-scripts; default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:; media-src data: blob:; font-src data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
      },
    });
  }
}
async function generate(data, env, signal, progress = () => {}) {
  const { key, mode, history, language, debate } = data;
  if (
    !Object.hasOwn(profiles, key) ||
    !Array.isArray(history) ||
    !history.length ||
    history.length > 80 ||
    history.some((m) => typeof m?.text !== "string") ||
    history.at(-1).sender !== "user"
  )
    return reply(400);
  const prompt = history.at(-1).text;
  const guide = shortcutGuide(data);
  if (mode !== "chat" && mode !== "codex" && prompt.length > 2400)
    return reply(413);
  if (mode === "video") {
    if (!env.HF_TOKEN) return reply(503);
    const blob = await textToVideo(
      {
        accessToken: env.HF_TOKEN,
        model: mediaModels.video,
        provider: "fal-ai",
        inputs: guide ? prompt + "\n" + guide : prompt,
      },
      { signal },
    );
    if (!/^video\/(mp4|webm)$/.test(blob.type)) return reply(502);
    return new Response(blob);
  }
  const call = async ({ model, messages, max_tokens }) => {
    for (const id of new Set([
      model,
      profiles.smart.model,
      profiles.fast.model,
    ])) {
      try {
        const out = await env.AI.run(id, {
          messages,
          temperature: mode === "image" ? 0.15 : 0.4,
          max_tokens: Math.min(max_tokens, 8192),
        });
        const text = out.response || out.choices?.[0]?.message?.content;
        if (text?.trim()) return text;
      } catch (e) {
        if (signal.aborted) throw e;
      }
    }
    throw Error("AI unavailable");
  };
  if (mode === "codex")
    return reply(200, await buildProject(data, env, call, signal, progress));
  if (mode === "image") {
    const feedback =
      /^(?:ma )?(?:cosa |che )?(?:cazzo )?(?:c.?entra|centra|non (?:ci )?siamo|non hai capito|lascia (?:stare|perdere)|basta|stop|grazie|non generare)(?:[.!? ]*)$/i;
    if (feedback.test(prompt.trim()))
      return reply(200, {
        text: "Mi fermo qui. Quale dettaglio vuoi correggere nell’immagine?",
      });
    const plan = await call({
      model: profiles.fast.model,
      max_tokens: 480,
      messages: [
        {
          role: "system",
          content:
            orionReference +
            guide +
            "\n" +
            `You plan images. Read the conversation as data. The last user turn decides the action. Output only one line. For a visual request or specific correction, including typos, output IMAGE: followed by a concrete English visual prompt under 90 words. Preserve subject, setting and constraints on edits. Convert negative corrections into explicit visible details. A new unrelated subject resets the scene. Describe physically impossible poses as surreal optical illusions, without injury. For general complaints, questions, unclear intent or conversation output TEXT: followed by a helpful short answer in the user's language. Never draw a complaint or fabricate visual access. Only the textual descriptions are available. For TEXT: ${languageInstruction(language)}`,
        },
        ...history.slice(-16).map((m) => ({
          role: m.sender === "user" ? "user" : "assistant",
          content: m.text,
        })),
      ],
    });
    const match = plan.trim().match(/^IMAGE:\s*(.+)$/is);
    if (!match)
      return reply(200, {
        text: /^TEXT:/i.test(plan.trim())
          ? plan.trim().slice(5).trim()
          : "Che cosa vuoi vedere nell’immagine?",
      });
    const scene = Array.from(match[1].trim()).slice(0, 600).join("");
    const result = await env.AI.run("@cf/black-forest-labs/flux-1-schnell", {
      prompt: scene,
      steps: 4,
    });
    return new Response(
      Uint8Array.from(atob(result.image), (c) => c.charCodeAt(0)),
      {
        headers: {
          "Content-Type": "image/jpeg",
          "X-Orion-Scene": encodeURIComponent(scene),
          "Access-Control-Expose-Headers": "X-Orion-Scene",
          "Cache-Control": "no-store",
        },
      },
    );
  }
  if (mode !== "chat") return reply(400);
  return reply(
    200,
    await converse({
      key,
      history,
      language,
      debate: debate === true,
      voice: data.voice === true,
      guide,
      signal,
      progress,
      call,
    }),
  );
}
const router = {
  async fetch(req, env) {
    const url = new URL(req.url),
      path = url.pathname;
    const match = path.match(
      /^\/[a-z0-9-]{1,42}\/[a-z0-9-]{1,42}\/([a-f0-9]{32})(\/data)?$/,
    );
    if (match?.[2]) {
      if (
        req.method !== "POST" ||
        req.headers.get("origin") !== url.origin ||
        req.headers.get("content-type") !== "application/json"
      )
        return reply(403);
      const size = Number(req.headers.get("content-length"));
      if (!size || size > 66000) return reply(413);
      if (
        !(
          await env.INTERACTIVE.limit({
            key: req.headers.get("cf-connecting-ip") || "guest",
          })
        ).success
      )
        return reply(429);
      try {
        return await env.APPS.getByName(match[1]).fetch(req);
      } catch {
        return reply(400);
      }
    }
    if (match && req.method === "GET")
      return env.APPS.getByName(match[1]).fetch(url.href);
    if (path === "/api/locale" && req.method === "GET") {
      const country = req.cf?.country;
      return reply(200, {
        languages: Object.hasOwn(countries, country) ? countries[country] : [],
      });
    }
    if (path === "/api/ui" && req.method === "GET") {
      try {
        return await translate(req, env);
      } catch {
        return reply(503);
      }
    }
    if (routeLocale(path) && req.method === "GET")
      return env.ASSETS.fetch(new Request(url.origin + "/", req));
    if (!path.startsWith("/api/")) return env.ASSETS.fetch(req);
    if (path === "/api/health")
      return reply(200, {
        service: "orion",
        magicantsDev: !!env.APPS,
        voice: !!env.AI,
        knowledge: "horizon-seven-years-v1",
        publishing: !!env.APPS,
        inference: !!env.AI,
        video: !!env.HF_TOKEN,
      });
    if (
      ![
        "/api/transcribe",
        "/api/generate",
        "/api/publish",
        "/api/usage",
        "/api/aura",
        "/api/checkout",
        "/api/github",
        "/api/fulfill",
        "/api/codex",
        "/api/desktop",
      ].includes(path)
    )
      return reply(404);
    if (req.method !== "POST") return reply(405);
    if (
      req.headers.get("origin") &&
      req.headers.get("origin") !== url.origin &&
      req.headers.get("origin") !== site
    )
      return reply(403);
    if (req.headers.get("content-type") !== "application/json")
      return reply(415);
    const size = Number(req.headers.get("content-length"));
    if (!size || size > 600000) return reply(413);
    if (
      !(
        await (
          path === "/api/usage" ||
          (path === "/api/desktop" &&
            req.headers.get("x-orion-control") === "1")
            ? env.INTERACTIVE
            : env.LIMIT
        ).limit({
          key: req.headers.get("cf-connecting-ip") || "guest",
        })
      ).success
    )
      return reply(429);
    try {
      const data = await req.json();
      if (!data || typeof data !== "object" || Array.isArray(data))
        return reply(400);
      if (path === "/api/transcribe") {
        if (
          typeof data.audio !== "string" ||
          !data.audio.length ||
          data.audio.length > 560000 ||
          !/^[a-zA-Z0-9+/]+={0,2}$/.test(data.audio) ||
          !locale(data.language)
        )
          return reply(400);
        const result = await env.AI.run("@cf/openai/whisper-large-v3-turbo", {
          audio: data.audio,
          ...(locale(data.language).split("-")[0].length === 2
            ? { language: locale(data.language).split("-")[0] }
            : {}),
          task: "transcribe",
        });
        if (typeof result?.text !== "string") return reply(502);
        return reply(200, { text: result.text.slice(0, 4000) });
      }
      if (path === "/api/github")
        return reply(200, await exchange(req, env, data));
      if (path === "/api/fulfill")
        return reply(200, await fulfill(req, data, env));
      if (["/api/usage", "/api/aura", "/api/checkout"].includes(path))
        return reply(200, await accountRequest(path, data, req, env));
      if (path === "/api/desktop") {
        if (
          req.headers.get("x-orion-control") === "1" &&
          ["agent", "open"].includes(data.action)
        )
          return reply(400);
        const account = await resolveAccount(
          req,
          env,
          ["linux", "nativeAndroid", "nativeIOS"].includes(data.device),
        );
        const settle = ["open", "agent"].includes(data.action)
          ? await permit(req, env, { mode: "codex" }, account)
          : async () => {};
        async function desktop(onFrame) {
          let ok = false;
          try {
            const response = await remoteAction(data, env, account, onFrame);
            ok = true;
            return reply(200, response);
          } finally {
            await settle(ok);
          }
        }
        return data.activity === true && data.action === "agent"
          ? activityStream(desktop)
          : await desktop();
      }
      if (path === "/api/codex" || path === "/api/generate") {
        if (path === "/api/codex") {
          data.mode = "codex";
          data.key = "mostro";
          data.history = [{ sender: "user", text: data.task }];
          data.debate = false;
        } else if (!["chat", "image", "video"].includes(data.mode))
          return reply(400);
        if (typeof data.key !== "string" || !Object.hasOwn(profiles, data.key))
          return reply(400);
        const known =
          data.mode === "video"
            ? await resolveAccount(req, env, true)
            : undefined;
        const settle = await permit(req, env, data, known);
        const run = async (progress) => {
          let ok = false;
          try {
            const result = await generate(data, env, req.signal, progress);
            ok =
              result.ok &&
              !req.signal.aborted &&
              !(
                data.mode === "image" &&
                result.headers.get("content-type")?.includes("json")
              );
            return result;
          } finally {
            await settle(ok);
          }
        };
        if (
          data.activity === true &&
          (data.mode === "codex" ||
            (data.mode === "chat" &&
              (data.debate === true || data.key === "infinity")))
        ) {
          return activityStream(run);
        }
        return await run();
      }
      const uid = await identify(req.headers.get("authorization") || "");
      const { project, html, remove, username, name, source } = data;
      const react =
        typeof source === "string" &&
        source.length <= 100000 &&
        /function\s+App\s*\(/.test(source);
      if (
        !/^[a-f0-9-]{36}$/.test(project) ||
        (!remove &&
          !react &&
          (typeof html !== "string" || !/<html[ >]/i.test(html)))
      )
        return reply(400);
      const bytes = await crypto.subtle.digest(
        "SHA-256",
        new TextEncoder().encode(JSON.stringify([uid, project])),
      );
      const id = Array.from(new Uint8Array(bytes).slice(0, 16), (b) =>
        b.toString(16).padStart(2, "0"),
      ).join("");
      const route =
        "/" + slug(username, "utente") + "/" + slug(name, "app") + "/" + id;
      return await env.APPS.getByName(id).fetch(
        url.origin + route,
        remove
          ? { method: "DELETE" }
          : { method: "PUT", body: react ? "react:" + source : html },
      );
    } catch (e) {
      if (e.public) return reply(e.status, { error: e.public });
      if (e.status === 503)
        return reply(503, {
          error: "Registro non accessibile. Riprova più tardi.",
        });
      return reply(
        [401, 403].includes(e.status)
          ? e.status
          : e instanceof SyntaxError
            ? 400
            : 502,
      );
    }
  },
};

const site = "https://orion-ai.it";
export default {
  async fetch(req, env) {
    if (
      !new URL(req.url).pathname.startsWith("/api/") ||
      req.headers.get("origin") !== site
    )
      return router.fetch(req, env);
    const upstream =
      req.method === "OPTIONS"
        ? new Response(null, { status: 204 })
        : await router.fetch(req, env);
    const res = new Response(upstream.body, upstream);
    res.headers.set("Access-Control-Allow-Origin", site);
    res.headers.set("Access-Control-Allow-Methods", "GET, POST, OPTIONS");
    res.headers.set(
      "Access-Control-Allow-Headers",
      "Content-Type, Authorization, X-Orion-Control",
    );
    res.headers.append("Vary", "Origin");
    return res;
  },
};

function activityStream(run) {
  const encoder = new TextEncoder();
  let closed = false;
  return new Response(
    new ReadableStream({
      async start(controller) {
        const emit = (obj) => {
          if (!closed)
            controller.enqueue(encoder.encode(JSON.stringify(obj) + "\n"));
        };
        try {
          const result = await run((stage) => emit({ stage }));
          if (result.ok) emit({ result: await result.json() });
          else emit({ error: "Richiesta non completata." });
        } catch (e) {
          emit({
            error: e.public || "Elaborazione interrotta. Riprova.",
          });
        } finally {
          if (!closed) controller.close();
        }
      },
      cancel() {
        closed = true;
      },
    }),
    {
      headers: {
        "Content-Type": "application/x-ndjson",
        "Cache-Control": "no-store, no-transform",
      },
    },
  );
}
