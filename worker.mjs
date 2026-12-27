import { publisher } from "./publish.mjs";
import { identify } from "./identity.mjs";
const bindings = new WeakMap();
export default {
  async fetch(request, env) {
    const path = new URL(request.url).pathname;
    if (!bindings.has(env)) bindings.set(env, publisher(env));
    const publish = bindings.get(env);
    const reply = (status, data = { error: "Richiesta non completata" }) =>
      Response.json(data, { status, headers: { "Cache-Control": "no-store" } });
    if (path === "/api/health")
      return reply(200, {
        service: "orion",
        publishing: !!publish,
        inference: false,
      });
    if (path !== "/api/publish") return reply(404);
    if (!publish) return reply(503);
    if (request.method !== "POST") return reply(405);
    if (request.headers.get("content-type") !== "application/json")
      return reply(415);
    const size = Number(request.headers.get("content-length"));
    if (!size || size > 600000) return reply(413);
    try {
      const uid = await identify(request.headers.get("authorization") || "");
      return reply(200, await publish(uid, (await request.json()) ?? {}));
    } catch (err) {
      return reply(err.status || (err instanceof SyntaxError ? 400 : 502));
    }
  },
};
