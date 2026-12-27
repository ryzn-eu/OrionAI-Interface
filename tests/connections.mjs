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
