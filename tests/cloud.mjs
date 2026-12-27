import { DatabaseSync } from "node:sqlite";
import test from "node:test";
import assert from "node:assert/strict";
import worker, { PublishedApp } from "../worker.mjs";
import { updateLedger } from "../ledger.mjs";
function mockAccounts() {
  const row = {};
  return {
    getByName() {
      return {
        fetch: async (url, init) =>
          Response.json(updateLedger(row, JSON.parse(init.body), Date.now())),
      };
    },
  };
}
test("Pubblicazione isolata, aggiornamento e ritiro", async () => {
  const db = new DatabaseSync(":memory:");
  const obj = new PublishedApp({
    storage: {
      sql: {
        exec(sql, ...params) {
          const rows = db.prepare(sql).all(...params);
          return { toArray: () => rows };
        },
      },
    },
  });
  const url =
    "https://orionai-interface.example.workers.dev/alfa/test/" + "a".repeat(32);
  const call = (method, body, path = url) =>
    obj.fetch(new Request(path, { method, body }));
  assert.equal((await (await call("PUT", "<html>1")).json()).url, url);
  await call("PUT", "<html>2", url.replace("test", "new"));
  const r = await call("GET");
  assert.match(
    r.headers.get("content-security-policy"),
    /sandbox allow-scripts;/,
  );
  assert.equal(await r.text(), "<html>2");
  assert.equal(
    (await call("GET", undefined, url.replace("test", "new"))).status,
    404,
  );
  await call("DELETE");
  assert.equal((await call("GET")).status, 404);
  db.close();
});
test("Chat senza chiave personale e fallback", async () => {
  const body = JSON.stringify({
    mode: "chat",
    key: "mostro",
    history: [{ sender: "user", text: "ciao" }],
  });
  const request = new Request("https://orion-ai.it/api/generate", {
    method: "POST",
    body,
    headers: {
      "Content-Length": String(body.length),
      "Content-Type": "application/json",
    },
  });
  let calls = 0;
  const res = await worker.fetch(request, {
    LIMIT: { limit: () => ({ success: true }) },
    ACCOUNTS: mockAccounts(),
    AI: {
      run() {
        if (!calls++) throw Error();
        return { response: "ok" };
      },
    },
  });
  assert.deepEqual(await res.json(), { text: "ok" });
  assert.equal(calls, 2);
});
test("CORS Orion e isolamento origini", async () => {
  const call = (origin, method) =>
    worker.fetch(
      new Request(
        "https://orionai-interface.dev-ryzn.workers.dev/api/publish",
        { method, headers: { origin } },
      ),
      {},
    );
  const site = "https://orion-ai.it";
  const r = await call(site, "OPTIONS");
  assert.equal(r.status, 204);
  assert.equal(r.headers.get("Access-Control-Allow-Origin"), site);
  assert.equal((await call(site, "POST")).status, 415);
  const bad = await call("https://example.org", "POST");
  assert.equal(bad.status, 403);
  assert.equal(bad.headers.get("Access-Control-Allow-Origin"), null);
});
test("Correzione con contesto e interruzione senza generare", async () => {
  const history = [
    { sender: "user", text: "crea un cane storto" },
    { sender: "ai", text: "foto di un cane" },
  ];
  const calls = [];
  const env = {
    LIMIT: { limit: () => ({ success: true }) },
    ACCOUNTS: mockAccounts(),
    AI: {
      run(model, inputs) {
        calls.push(inputs);
        return inputs.messages
          ? { response: "IMAGE: dog tilting its head" }
          : { image: "YQ==" };
      },
    },
  };
  async function send(text) {
    const body = JSON.stringify({
      key: "fast",
      mode: "image",
      history: [...history, { sender: "user", text }],
    });
    return worker.fetch(
      new Request("https://orion-ai.it/api/generate", {
        method: "POST",
        body,
        headers: {
          "Content-Length": Buffer.byteLength(body),
          "Content-Type": "application/json",
        },
      }),
      env,
    );
  }
  const r = await send("nen e storto");
  assert.match(calls[0].messages[1].content, /cane/);
  assert.match(calls[1].prompt, /dog/);
  assert.equal(
    decodeURIComponent(r.headers.get("X-Orion-Scene")),
    calls[1].prompt,
  );
  assert.ok((await (await send("cosa cazzo centra")).json()).text);
  assert.equal(calls.length, 2);
});
test("Fasi del confronto trasmesse in ordine", async () => {
  const body = JSON.stringify({
    activity: true,
    debate: true,
    mode: "chat",
    key: "fast",
    history: [{ sender: "user", text: "ciao" }],
  });
  const r = await worker.fetch(
    new Request("https://orion-ai.it/api/generate", {
      method: "POST",
      body,
      headers: {
        "Content-Length": Buffer.byteLength(body),
        "Content-Type": "application/json",
      },
    }),
    {
      LIMIT: { limit: () => ({ success: true }) },
      ACCOUNTS: mockAccounts(),
      AI: { run: async () => ({ response: "ok" }) },
    },
  );
  const events = (await r.text())
    .trim()
    .split("\n")
    .map((line) => JSON.parse(line));
  assert.deepEqual(
    events.slice(0, 3).map((e) => e.stage),
    ["1/3 · Proposta", "2/3 · Revisione", "3/3 · Sintesi"],
  );
  assert.equal(events.at(-1).result.text, "ok");
});
test("Dopo la prova l’API respinge piani inventati e rimborsa una generazione fallita", async (t) => {
  t.mock.method(Date, "now", () => Date.parse("2027-01-11T08:00:00Z"));
  const env = {
    ACCOUNTS: mockAccounts(),
    LIMIT: { limit: () => ({ success: true }) },
    INTERACTIVE: { limit: () => ({ success: true }) },
    AI: {
      run: async () => {
        throw Error();
      },
    },
  };
  const send = (path, input = {}) => {
    const body = JSON.stringify(input);
    return worker.fetch(
      new Request("https://orion-ai.it/api/" + path, {
        method: "POST",
        body,
        headers: {
          "Content-Length": Buffer.byteLength(body),
          "Content-Type": "application/json",
        },
      }),
      env,
    );
  };
  const request = {
    mode: "chat",
    key: "mostro",
    plan: "enterprise",
    trial: true,
    history: [{ sender: "user", text: "ciao" }],
  };
  assert.equal(
    (await send("codex", { task: "prova", plan: "enterprise" })).status,
    429,
  );
  assert.equal((await send("generate", request)).status, 502);
  assert.equal((await (await send("usage")).json()).remaining.credits, 30);
  env.AI.run = async () => ({ response: "ok" });
  for (let i = 0; i < 5; i++)
    assert.equal((await send("generate", request)).status, 200);
  assert.equal((await send("generate", request)).status, 429);
  assert.equal((await (await send("usage")).json()).remaining.credits, 0);
});
