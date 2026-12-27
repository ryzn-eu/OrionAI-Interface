import { DatabaseSync } from "node:sqlite";
import { test } from "node:test";
import assert from "node:assert/strict";
import worker, { PublishedApp } from "../worker.mjs";
import { converse } from "../models.js";
import { developerGuide } from "../magicants/project.mjs";
test("Magicants DEV attiva la guida React soltanto su richiesta", async () => {
  for (const dev of [true, false]) {
    await converse({
      key: "mostro",
      guide: dev ? developerGuide : "",
      history: [{ sender: "user", text: "Crea app" }],
      language: "it",
      signal: new AbortController().signal,
      progress() {},
      call: async ({ messages }) => {
        assert.equal(messages[0].content.includes("useCloudState"), dev);
        return "ok";
      },
    });
  }
});
test("Cloudflare SQLite per visitatore, aggiornamento e ritiro", async () => {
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
  const env = {
    APPS: { getByName: () => obj },
    INTERACTIVE: { limit: () => ({ success: true }) },
  };
  const origin = "https://apps.example";
  const url = origin + "/demo/test/" + "3".repeat(32);
  const put = () =>
    obj.fetch(
      new Request(url, {
        method: "PUT",
        body: 'react:function App(){return <div>{"</script><script>window.pwn=1</script>"}</div>}',
      }),
    );
  const visitor = crypto.randomUUID();
  const post = async (data, site = origin) => {
    const body = JSON.stringify(data);
    return worker.fetch(
      new Request(url + "/data", {
        method: "POST",
        body,
        headers: {
          "content-type": "application/json",
          "content-length": String(Buffer.byteLength(body)),
          origin: site,
        },
      }),
      env,
    );
  };
  await put();
  const page = await obj.fetch(new Request(url));
  const html = await page.text();
  assert.ok(
    html.includes('sandbox="allow-scripts"') &&
      !html.includes("<script>window.pwn"),
  );
  assert.equal((await post({ visitor }, "https://other.example")).status, 403);
  assert.equal((await post({ visitor: "bad" })).status, 400);
  assert.equal((await post({ visitor, value: [1, 2] })).status, 200);
  await put();
  assert.deepEqual(await (await post({ visitor })).json(), { value: [1, 2] });
  assert.deepEqual(
    await (await post({ visitor: crypto.randomUUID() })).json(),
    { value: null },
  );
  await obj.fetch(new Request(url, { method: "DELETE" }));
  assert.equal((await post({ visitor })).status, 404);
  await put();
  assert.deepEqual(await (await post({ visitor })).json(), { value: null });
  db.close();
});
