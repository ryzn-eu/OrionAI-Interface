import test from "node:test";
import assert from "node:assert/strict";
import { once } from "node:events";
import { createApp } from "../server.mjs";
test("Accesso, payload, isolamento file e limiti API", async (t) => {
  const s = createApp({
    active: true,
    auth: async (token) => {
      if (token !== "Bearer fixture")
        throw Object.assign(Error(), { status: 401 });
      return "fixture";
    },
    infer: async () => ({ text: "ok" }),
  }).listen(0, "127.0.0.1");
  await once(s, "listening");
  t.after(() => s.close());
  const url = "http://127.0.0.1:" + s.address().port;
  const body = {
    key: "fast",
    mode: "video",
    history: [{ sender: "user", text: "Luna" }],
  };
  const post = (payload = body, authorization = "Bearer fixture") =>
    fetch(url + "/api/generate", {
      method: "POST",
      headers: { authorization, "content-type": "application/json" },
      body: JSON.stringify(payload),
    });
  assert.equal((await fetch(url + "/server.mjs")).status, 404);
  assert.equal((await post(body, "")).status, 401);
  assert.equal((await post({ ...body, key: ["fast"] })).status, 400);
  assert.equal(
    (await post({ ...body, history: [{ sender: "system", text: "x" }] }))
      .status,
    400,
  );
  assert.deepEqual(await (await post()).json(), { text: "ok" });
  assert.equal((await post()).status, 200);
  assert.equal((await post()).status, 429);
});
