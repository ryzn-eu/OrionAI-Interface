import { locale, languageName } from "./locale.js";
import groups from "./strings.json" with { type: "json" };
export async function translate(req, env) {
  const url = new URL(req.url);
  const lang = locale(url.searchParams.get("lang")),
    id = Number(url.searchParams.get("group"));
  if (!lang || !Number.isInteger(id) || !groups[id])
    return new Response(null, { status: 400 });
  const source = groups[id];
  const cache = globalThis.caches?.default;
  const key = url.origin + "/api/ui?v=4&lang=" + lang + "&group=" + id;
  const hit = await cache?.match(key);
  if (hit) return hit;
  if (
    !(
      await env.LIMIT.limit({
        key: "ui:" + (req.headers.get("cf-connecting-ip") || "guest"),
      })
    ).success
  )
    return new Response(null, { status: 429 });
  const result = await env.AI.run("@cf/meta/llama-3.3-70b-instruct-fp8-fast", {
    messages: [
      {
        role: "system",
        content:
          "Translate Italian software UI strings to " +
          languageName(lang) +
          " (" +
          lang +
          "). Respond with ONE valid JSON object, same numeric keys and number of fields. Translate values only. Keep brand names, numbers, dates and formatting. No commentary or markdown fences.",
      },
      { role: "user", content: JSON.stringify({ ...source }) },
    ],
    temperature: 0,
    max_tokens: 3600,
    response_format: { type: "json_object" },
  });
  const raw = result.response;
  const parsed = typeof raw === "string" ? JSON.parse(raw) : raw;
  const data = parsed?.translations || parsed?.strings || parsed;
  if (!data || typeof data !== "object")
    return new Response(null, { status: 502 });
  const values = source.map((s, i) =>
    typeof data?.[i] === "string" &&
    data[i].trim() &&
    !/EMPLARY|[\x27"]\d+[\x27"]\s*:|<script/i.test(data[i]) &&
    data[i].length < Math.max(120, s.length * 6)
      ? data[i].trim()
      : s,
  );
  if (values.every((s, i) => s === source[i]) && source.length > 5)
    return new Response(null, { status: 502 });
  const response = Response.json(values, {
    headers: { "Cache-Control": "public,max-age=604800" },
  });
  if (cache) await cache.put(key, response.clone());
  return response;
}
