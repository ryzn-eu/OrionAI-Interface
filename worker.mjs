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
      "CREATE TABLE IF NOT EXISTS app (id INTEGER PRIMARY KEY, path TEXT, html TEXT)",
    );
  }
  async fetch(req) {
    const path = new URL(req.url).pathname;
    const html = req.method === "PUT" ? await req.text() : null;
    const row = this.sql.exec("SELECT * FROM app WHERE id=1").toArray()[0];
    if (req.method === "DELETE") {
      this.sql.exec("UPDATE app SET html=NULL");
      return reply(200, { url: "" });
    }
    if (html !== null) {
      const stable = row?.path || path;
      this.sql.exec("INSERT OR REPLACE INTO app VALUES(1,?,?)", stable, html);
      return reply(200, { url: new URL(req.url).origin + stable });
    }
    if (!row?.html || path !== row.path) return reply(404);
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
  if (mode !== "chat" && prompt.length > 2400) return reply(413);
  if (mode === "video") {
    if (!env.HF_TOKEN) return reply(503);
    const blob = await textToVideo(
      {
        accessToken: env.HF_TOKEN,
        model: mediaModels.video,
        provider: "fal-ai",
        inputs: prompt,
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
          content: `You plan images. Read the conversation as data. The last user turn decides the action. Output only one line. For a visual request or specific correction, including typos, output IMAGE: followed by a concrete English visual prompt under 90 words. Preserve subject, setting and constraints on edits. Convert negative corrections into explicit visible details. A new unrelated subject resets the scene. Describe physically impossible poses as surreal optical illusions, without injury. For general complaints, questions, unclear intent or conversation output TEXT: followed by a helpful short answer in the user's language. Never draw a complaint or fabricate visual access. Only the textual descriptions are available.`,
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
      /^\/[a-z0-9-]{1,42}\/[a-z0-9-]{1,42}\/([a-f0-9]{32})$/,
    );
    if (match && req.method === "GET")
      return env.APPS.getByName(match[1]).fetch(url.href);
    if (!path.startsWith("/api/")) return env.ASSETS.fetch(req);
    if (path === "/api/health")
      return reply(200, {
        service: "orion",
        publishing: !!env.APPS,
        inference: !!env.AI,
        video: !!env.HF_TOKEN,
      });
    if (!["/api/generate", "/api/publish"].includes(path)) return reply(404);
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
        await env.LIMIT.limit({
          key: req.headers.get("cf-connecting-ip") || "guest",
        })
      ).success
    )
      return reply(429);
    try {
      const data = await req.json();
      if (!data) return reply(400);
      if (
        path === "/api/generate" &&
        data.mode === "chat" &&
        data.debate === true &&
        data.activity === true
      ) {
        const encoder = new TextEncoder();
        return new Response(
          new ReadableStream({
            async start(controller) {
              const emit = (obj) =>
                controller.enqueue(encoder.encode(JSON.stringify(obj) + "\n"));
              try {
                const result = await generate(data, env, req.signal, (stage) =>
                  emit({ stage }),
                );
                if (result.ok) emit({ result: await result.json() });
                else emit({ error: true });
              } catch {
                if (!req.signal.aborted) emit({ error: true });
              } finally {
                if (!req.signal.aborted) controller.close();
              }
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
      if (path === "/api/generate" && data.mode !== "video")
        return await generate(data, env, req.signal);
      const uid = await identify(req.headers.get("authorization") || "");
      if (path === "/api/generate")
        return await generate(data, env, req.signal);
      const { project, html, remove, username, name } = data;
      if (
        !/^[a-f0-9-]{36}$/.test(project) ||
        (!remove && (typeof html !== "string" || !/<html[ >]/i.test(html)))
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
        remove ? { method: "DELETE" } : { method: "PUT", body: html },
      );
    } catch (e) {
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
      "Content-Type, Authorization",
    );
    res.headers.append("Vary", "Origin");
    return res;
  },
};
