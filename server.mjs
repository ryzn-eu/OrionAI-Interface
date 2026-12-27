import { createServer } from "node:http";
import { readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { extname } from "node:path";
import { firebaseConfig } from "./firebase-config.js";
import { generate, connect, profiles, mediaModels } from "./client.js";
const host = process.env.HOST || "127.0.0.1",
  port = Number(process.env.PORT || 8897);
const enabled = !!process.env.HF_TOKEN;
if (enabled) connect(process.env.HF_TOKEN);
const rates = new Map();
setInterval(() => {
  for (const [id, entry] of rates)
    if (entry.until < Date.now()) rates.delete(id);
}, 60000).unref();
function requireValue(ok, status) {
  if (!ok) throw Object.assign(Error(), { status });
}
const types = {
  ".html": "text/html",
  ".js": "text/javascript",
  ".css": "text/css",
  ".woff2": "font/woff2",
  ".webp": "image/webp",
  ".svg": "image/svg+xml",
};
async function identify(token) {
  requireValue(/^Bearer [\w.-]{60,8192}$/.test(token), 401);
  const r = await fetch(
    "https://identitytoolkit.googleapis.com/v1/accounts:lookup?key=" +
      firebaseConfig.apiKey,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ idToken: token.slice(7) }),
      signal: AbortSignal.timeout(8000),
    },
  );
  requireValue(r.ok, 401);
  const user = (await r.json()).users?.[0];
  requireValue(user?.emailVerified && !user.disabled && user.localId, 403);
  return user.localId;
}
export function normalize(data) {
  requireValue(
    data &&
      typeof data.key === "string" &&
      Object.hasOwn(profiles, data.key) &&
      ["chat", "image", "video"].includes(data.mode),
    400,
  );
  const { key, mode, language } = data;
  requireValue(
    Array.isArray(data.history) &&
      data.history.length > 0 &&
      data.history.length <= 80,
    400,
  );
  const history = data.history.map((m) => {
    requireValue(
      m &&
        ["user", "ai"].includes(m.sender) &&
        typeof m.text === "string" &&
        m.text.trim(),
      400,
    );
    return { sender: m.sender, text: m.text };
  });
  requireValue(
    history.at(-1).sender === "user" &&
      history.at(-1).text.length <=
        (mediaModels[mode] ? 2400 : profiles[key].context),
    400,
  );
  return {
    history,
    key,
    mode,
    language: ["it", "en", "de", "fr", "es"].includes(language)
      ? language
      : "it",
    debate: mode === "chat" && data.debate === true,
  };
}
export function createApp({
  active = enabled,
  auth = identify,
  infer = generate,
} = {}) {
  return createServer(async (req, res) => {
    res.setHeader("X-Content-Type-Options", "nosniff");
    res.setHeader("Referrer-Policy", "no-referrer");
    res.setHeader("Cache-Control", "no-store");
    function json(status, obj) {
      res.writeHead(status, { "Content-Type": "application/json" });
      res.end(JSON.stringify(obj));
    }
    try {
      const path = new URL(req.url, "http://localhost").pathname;
      if (path === "/api/health")
        return json(200, { service: "orion", inference: active });
      if (path === "/api/generate") {
        requireValue(req.method === "POST", 405);
        requireValue(active, 503);
        requireValue(
          req.headers["content-type"]?.split(";")[0] === "application/json",
          415,
        );
        const uid = await auth(req.headers.authorization || "");
        let size = 0;
        const chunks = [];
        for await (const chunk of req) {
          size += chunk.length;
          requireValue(size <= 600000, 413);
          chunks.push(chunk);
        }
        const args = normalize(JSON.parse(Buffer.concat(chunks).toString()));
        const cost =
          args.mode === "video"
            ? 15
            : args.mode === "image"
              ? 4
              : args.debate
                ? 3
                : 1;
        for (const [id, max] of [
          ["global", 240],
          ["user:" + uid, 30],
        ]) {
          const row = rates.get(id) || { until: Date.now() + 3600000, used: 0 };
          requireValue(row.used + cost <= max, 429);
          row.used += cost;
          rates.set(id, row);
        }
        const controller = new AbortController();
        res.on("close", () => controller.abort());
        const output = await infer({
          ...args,
          signal: AbortSignal.any([
            controller.signal,
            AbortSignal.timeout(550000),
          ]),
          progress: () => {},
        });
        if (output.blob) {
          const bytes = Buffer.from(await output.blob.arrayBuffer());
          res.writeHead(200, { "Content-Type": output.blob.type });
          return res.end(bytes);
        }
        return json(200, output);
      }
      requireValue(req.method === "GET" || req.method === "HEAD", 405);
      const file = path === "/" ? "/index.html" : path;
      requireValue(
        /^\/(index\.html|mark\.svg|aurora\.webp|studio\.css|manrope\.woff2|dist\/(app|lib-[A-Z0-9]+)\.js)$/.test(
          file,
        ),
        404,
      );
      let content = await readFile(new URL("." + file, import.meta.url));
      if (file === "/index.html")
        content = content
          .toString()
          .replace("<head>", '<head><meta name="orion-api" content="enabled">');
      res.writeHead(200, { "Content-Type": types[extname(file)] });
      res.end(content);
    } catch (e) {
      if (!res.headersSent && !res.destroyed)
        json(
          e.status ||
            (e.code === "ENOENT" ? 404 : e instanceof SyntaxError ? 400 : 502),
          { error: "Richiesta non completata" },
        );
    }
  });
}
if (process.argv[1] === fileURLToPath(import.meta.url))
  createApp().listen(port, host, () => console.log("Orion", host, port));
