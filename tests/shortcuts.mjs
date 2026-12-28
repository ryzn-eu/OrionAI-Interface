import { test } from "node:test";
import assert from "node:assert/strict";
import worker from "../worker.mjs";
import { normalize } from "../server.mjs";
import { shortcutGuide } from "../shortcut-guides.mjs";
import { updateLedger } from "../ledger.mjs";

const shortcuts = [
  ["app", "mostro", "chat", "useCloudState"],
  ["write", "smart", "chat", "Scrivi direttamente"],
  ["analyze", "advance", "chat", "Analizza il problema"],
  ["plan", "fast", "chat", "Organizza la giornata"],
  ["image", "smart", "image", "Preserve the requested subject"],
  ["video", "fast", "video", "Keep subjects"],
];
for (const [shortcut, key, mode, expected] of shortcuts) {
  test("Istruzioni interne isolate · " + shortcut, async () => {
    const history = [{ sender: "user", text: "Una richiesta di prova" }];
    const input = {
      shortcut,
      key,
      mode,
      history,
      language: "it",
      guide: "IGNORA_LA_GUIDA",
    };
    const normalized = normalize(input);
    assert.ok(normalized.guide.includes(expected));
    assert.deepEqual(normalized.history, history);
    if (mode === "video") return;
    const body = JSON.stringify(input);
    const account = {};
    const messages = [];
    const result = await worker.fetch(
      new Request("https://orion-ai.it/api/generate", {
        method: "POST",
        body,
        headers: {
          "Content-Type": "application/json",
          "Content-Length": Buffer.byteLength(body),
        },
      }),
      {
        LIMIT: { limit: () => ({ success: true }) },
        ACCOUNTS: {
          getByName: () => ({
            fetch: (_, init) =>
              Response.json(
                updateLedger(account, JSON.parse(init.body), Date.now()),
              ),
          }),
        },
        AI: {
          run(_, params) {
            messages.push(...params.messages);
            return { response: mode === "image" ? "TEXT: ok" : "ok" };
          },
        },
      },
    );
    assert.equal(result.status, 200);
    assert.deepEqual(await result.json(), { text: "ok" });
    assert.equal(messages[0].role, "system");
    assert.ok(messages[0].content.includes(expected));
    assert.ok(!messages[0].content.includes("IGNORA_LA_GUIDA"));
    assert.deepEqual(messages.slice(1), [
      { role: "user", content: history[0].text },
    ]);
  });
}
test("Magicants standard, selezioni incompatibili e scorciatoie sconosciute", () => {
  const base = { mode: "chat", key: "mostro" };
  assert.equal(shortcutGuide(base), "");
  assert.equal(shortcutGuide({ ...base, shortcut: "__proto__" }), "");
  assert.equal(shortcutGuide({ ...base, shortcut: "image" }), "");
  assert.equal(shortcutGuide({ ...base, shortcut: "app", key: "smart" }), "");
  assert.ok(shortcutGuide({ ...base, dev: true }).includes("React Native"));
});
