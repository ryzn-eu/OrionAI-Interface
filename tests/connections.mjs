import test from "node:test";
import assert from "node:assert/strict";
import { githubProject, exchange } from "../github.mjs";
import { drivePreview } from "../agent.mjs";
import { remoteAction } from "../codexk.mjs";
const user = { uid: "id" };
test("Lettura e commit GitHub vincolati all’ID, ramo e file autorizzati", async () => {
  const config = {
    token: "private",
    repo: "demo/example",
    branch: "draft",
    path: "app/index.html",
    write: true,
  };
  const env = { GITHUB_WORKSPACES: JSON.stringify({ id: config }) };
  assert.equal(githubProject(env, { uid: "other" }), null);
  assert.ok(!githubProject(env, user).token);
  const body = { repo: "other", path: "other", action: "read" };
  const req = new Request("https://orion-ai.it/api/github");
  const sha = "a".repeat(40);
  const request = async (url, opt) => {
    assert.ok(
      url.startsWith(
        "https://api.github.com/repos/demo/example/contents/app/index.html",
      ),
    );
    if (opt.method === "PUT") {
      assert.equal(JSON.parse(opt.body).branch, "draft");
      return Response.json({ content: { sha } });
    }
    return Response.json({
      type: "file",
      encoding: "base64",
      content: Buffer.from("<html>È</html>").toString("base64"),
      sha,
    });
  };
  const call = (data) => exchange(req, env, data, request, () => user);
  const read = await call(body);
  assert.equal(read.html, "<html>È</html>");
  await assert.rejects(call({ ...read, action: "commit" }), { status: 403 });
  assert.equal(
    (await call({ ...read, action: "commit", confirm: true })).sha,
    sha,
  );
});
test("Agente, clic esplicito, azione da modello e stato visibile", async () => {
  for (const goal of [
    "Premi il pulsante Prova una volta",
    "Verifica il pulsante",
  ]) {
    let count = 0;
    const frame = {
      url: () => "about:srcdoc",
      evaluate: async (fn, params) => {
        if (params) {
          assert.equal(params.id, 0);
          count++;
          return true;
        }
        if (String(fn).includes("querySelectorAll"))
          return {
            visible: count ? "42" : "Prova",
            controls: [{ id: 0, label: count ? "42" : "Prova" }],
          };
        return "42";
      },
    };
    const result = await drivePreview(
      { frames: () => [frame] },
      {
        AI: {
          run: async () => ({
            response: count ? '{"done":"OK"}' : '{"click":"0"}',
          }),
        },
      },
      goal,
    );
    assert.equal(count, 1);
    assert.ok(result.some((t) => t.includes("42")));
  }
});
test("Un dispositivo native non è utilizzabile senza sessione", async () => {
  await assert.rejects(
    remoteAction(
      { device: "nativeAndroid", action: "refresh" },
      {},
      { user, send: () => ({}) },
    ),
    { status: 410 },
  );
});
import { updateLedger } from "../ledger.mjs";
test("Linux, Android e iOS con comando autorizzato, conferma monouso e target stabile", async (t) => {
  for (const device of ["linux", "nativeAndroid", "nativeIOS"]) {
    const row = {},
      account = { user, send: (op) => updateLedger(row, op, Date.now()) };
    const url = "https://devices.example/session/private";
    const config = {
      url,
      token: "only-for-test",
      expires: new Date(Date.now() + 360000).toISOString(),
      testControls: { Aggiungi: "add" },
    };
    const env = {
      DEVICE_SESSIONS: JSON.stringify({ id: { [device]: config } }),
      AI: { run: async () => ({ response: "0" }) },
    };
    let element = "button-1",
      clicks = 0;
    const mock = t.mock.method(globalThis, "fetch", async (u, opts) => {
      assert.equal(opts.headers.Authorization, "Bearer only-for-test");
      assert.ok(u.startsWith(url + "/"));
      const path = u.slice(url.length);
      let value;
      if (path === "/elements") {
        assert.deepEqual(
          JSON.parse(opts.body),
          device === "linux"
            ? { using: "css selector", value: '[data-testid="add"]' }
            : { using: "accessibility id", value: "add" },
        );
        value = [{ "element-6066-11e4-a52e-4f735466cecf": element }];
      } else if (path === "/screenshot") value = "AA==";
      else if (path === "/element/" + element + "/click") {
        clicks++;
        value = null;
      } else if (
        path === "/element/" + element + "/displayed" ||
        path === "/element/" + element + "/enabled"
      )
        value = true;
      else assert.fail(path);
      return Response.json({ value });
    });
    let ticket;
    const call = (action, args = {}) =>
      remoteAction({ device, ticket, action, ...args }, env, account);
    ({ ticket } = await call("open"));
    const propose = async (goal = "Premi Aggiungi") => {
      const r = await call("agent", { goal });
      assert.equal(r.proposal.label, "Aggiungi");
      assert.ok(!JSON.stringify(r).includes("button-"));
      return { nonce: r.proposal.nonce, confirm: true };
    };
    const proof = await propose();
    await assert.rejects(call("approve", { ...proof, confirm: false }), {
      status: 403,
    });
    await assert.rejects(call("approve", { ...proof, nonce: "wrong" }), {
      status: 409,
    });
    assert.equal(clicks, 0);
    const r = await call("approve", proof);
    assert.deepEqual(r.steps, ["Premuto · Aggiungi"]);
    await assert.rejects(call("approve", proof), { status: 409 });
    const old = await propose("Incrementa il contatore");
    element = "button-2";
    await assert.rejects(call("approve", old), { status: 409 });
    const expired = await propose();
    row.native.pending.until = 1;
    await assert.rejects(call("approve", expired), { status: 409 });
    const replaced = await propose();
    config.url = url + "-other";
    env.DEVICE_SESSIONS = JSON.stringify({ id: { [device]: config } });
    await assert.rejects(call("approve", replaced), { status: 410 });
    assert.equal(clicks, 1);
    mock.mock.restore();
  }
});
