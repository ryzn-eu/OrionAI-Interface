import test from "node:test";
import assert from "node:assert/strict";
import { publisher } from "../publish.mjs";
test("Workers separati per utente, aggiornamento stabile, ritiro e permessi", async () => {
  const calls = [];
  const publish = publisher(
    {
      CLOUDFLARE_ACCOUNT_ID: "a".repeat(32),
      CLOUDFLARE_API_TOKEN: "fixture",
      ORION_DEPLOY_SECRET: "b".repeat(32),
      ORION_PUBLISH_UIDS: "one,two",
    },
    async (url, options) => {
      calls.push([url, options]);
      return Response.json({ success: true, result: { subdomain: "test" } });
    },
  );
  const app = {
    project: crypto.randomUUID(),
    html: "<html><script>window.x=1</script></html>",
  };
  await assert.rejects(publish("x", app), { status: 403 });
  const a = await publish("one", app);
  assert.match(a.url, /^https:\/\/magicants-[a-f0-9]{20}\.test\.workers\.dev$/);
  assert.equal(calls[1][1].method, "PUT");
  const source = await calls[1][1].body.get("app.js").text();
  const worker = await import(
    "data:text/javascript," + encodeURIComponent(source)
  );
  assert.equal(await worker.default.fetch().text(), app.html);
  assert.deepEqual(a, await publish("one", app));
  assert.notDeepEqual(a, await publish("two", app));
  await publish("one", { project: app.project, remove: true });
  assert.equal(calls.at(-1)[1].method, "DELETE");
  assert.equal(calls.at(-1)[0], calls[1][0]);
});
