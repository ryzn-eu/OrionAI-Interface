import test from "node:test";
import assert from "node:assert/strict";
import { converse, context, profiles } from "../models.js";
const user = { sender: "user", text: "Crea una dashboard in React" };
test("Profili e confronto", async () => {
  assert.equal(new Set(Object.values(profiles).map((p) => p.model)).size, 5);
  for (const key of Object.keys(profiles)) {
    for (const debate of [true, false]) {
      const requests = [];
      const result = await converse({
        key,
        debate,
        language: "it",
        history: [user],
        signal: new AbortController().signal,
        progress() {},
        call: async (data) => {
          requests.push(data);
          return "risposta" + requests.length;
        },
      });
      assert.equal(
        new Set(requests.map((r) => r.model)).size,
        debate || key === "infinity" ? 3 : 1,
      );
      assert.equal(requests.at(-1).model, profiles[key].model);
      assert.equal(result.text, "risposta" + requests.length);
      if (debate || key === "infinity")
        assert.match(
          requests[2].messages.at(-1).content,
          /risposta1.*risposta2/s,
        );
    }
  }
});
test("La cronologia esclude media, errori e saluti", () => {
  const rows = context(
    [
      { ...user, mediaPrompt: true },
      { ...user, failed: true },
      { ...user, modelType: "Orion Core" },
      user,
    ],
    500,
  );
  assert.deepEqual(rows, [{ role: "user", content: user.text }]);
  assert.throws(() => context([user], 1));
});
test("Interruzione prima della seconda chiamata", async () => {
  const ctrl = new AbortController();
  let calls = 0;
  await assert.rejects(
    converse({
      key: "mostro",
      history: [user],
      debate: true,
      signal: ctrl.signal,
      progress() {},
      call: async () => {
        calls++;
        ctrl.abort();
        return "ok";
      },
    }),
  );
  assert.equal(calls, 1);
});
