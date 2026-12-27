import test from "node:test";
import assert from "node:assert/strict";
import { trialEnd, cost, plans, priceFor } from "../plans.js";
import { updateLedger, dayOf, accountState } from "../ledger.mjs";
import { validateLicense, verifyAura } from "../aura.mjs";
import { fulfill, permit } from "../billing.mjs";
import { remoteAction } from "../codexk.mjs";
const start = Date.parse("2027-01-09T23:00:00Z");
const user = { uid: "id", email: "test@example.org" };
const charge = (s, bucket = "credits", amount = 1, t = start) =>
  updateLedger(s, { action: "reserve", cost: [bucket, amount] }, t);
const settle = (s, h, success, t = start) =>
  updateLedger(s, { action: "settle", id: h.id, success }, t);
const buy = (s, sku, t = start) => updateLedger(s, { action: "quote", sku }, t);
const activate = (s, q, t = start) =>
  updateLedger(s, { action: "fulfill", id: q.id, cents: q.cents }, t);
test("Prova in Italia, scadenza esclusiva e mezzanotte con ora legale", () => {
  assert.equal(trialEnd, start);
  const s = {};
  for (const bucket of ["credits", "infinity", "codex"])
    assert.equal(charge(s, bucket, 5000, start - 1).trial, true);
  assert.equal(dayOf(start - 1), "2027-01-09");
  assert.equal(dayOf(start), "2027-01-10");
  assert.equal(dayOf(Date.parse("2027-07-02T22:00:00Z")), "2027-07-03");
  assert.equal(accountState(s, start).remaining.credits, 30);
  assert.equal(charge(s, "codex").status, 429);
  assert.equal(charge(s, "infinity").status, 429);
  assert.equal(
    activate(s, buy(s, "enterprise", start - 20), start - 10).status,
    409,
  );
});
test("Accantonamento in parallelo, rimborso una sola volta e reset", () => {
  const s = {};
  const h = charge(s, "credits", 30);
  assert.equal(charge(s).status, 429);
  settle(s, h, false);
  settle(s, h, false);
  assert.equal(s.used.credits, 0);
  const p = charge(s, "credits", 30);
  settle(s, p, true);
  assert.equal(charge(s).status, 429);
  assert.ok(charge(s, "credits", 30, start + 86400000).id);
  assert.equal(
    charge(s, "credits", 30, start + 86400000 + 901000).status,
    undefined,
  );
  assert.deepEqual(cost({ mode: "chat", key: "mostro", debate: true }), [
    "credits",
    18,
  ]);
  assert.deepEqual(cost({ mode: "chat", key: "infinity", debate: true }), [
    "infinity",
    1,
  ]);
  assert.deepEqual(cost({ mode: "image", key: "infinity" }), ["credits", 8]);
});
test("Plus, Enterprise e riserva Infinity extra con conferma idempotente", () => {
  const s = {};
  const q = buy(s, "plus");
  assert.equal(q.cents, 1499);
  assert.equal(activate(s, q).plan, "plus");
  assert.equal(activate(s, q).status, 409);
  settle(s, charge(s, "codex", plans.plus.codex), true);
  assert.equal(charge(s, "codex").status, 429);
  settle(s, charge(s, "infinity", plans.plus.infinity), true);
  assert.equal(charge(s, "infinity").status, 429);
  const pack = buy(s, "pack");
  assert.equal(activate(s, pack).extra, 10);
  const extra = charge(s, "infinity");
  assert.equal(s.extra, 9);
  settle(s, extra, false);
  assert.equal(s.extra, 10);
  const e = buy(s, "enterprise");
  assert.equal(activate(s, e).remaining.codex, null);
  assert.ok(charge(s, "codex", 500).id);
  assert.equal(accountState(s, start + 31 * 86400000).plan, "free");
});
test("Aura Più, sconto solo Plus, scadenza e controllo della titolarità", async () => {
  const code = "AURA-157-367-64";
  const rec = {
    licenseKey: code,
    status: "ATTIVO",
    uid: "hzn-1",
    type: "Aura+ v2 Instant License",
    userEmail: user.email,
    createdAt: "2026-01-01",
    expiresAt: "2030-01-01",
  };
  assert.equal(validateLicense(rec, code, user, start), true);
  for (const change of [
    { status: "REVOCATO" },
    { uid: "" },
    { userEmail: "other@example.org" },
    { preactivation: true },
    { expiresAt: "2027-01-09" },
    { licenseKey: "invalid" },
  ])
    assert.equal(
      validateLicense({ ...rec, ...change }, code, user, start),
      false,
    );
  assert.equal(
    validateLicense(rec, code, { ...user, auraUid: "another" }, start),
    false,
  );
  const check = await verifyAura(user, code, "horizongls", {}, async (url) => {
    assert.ok(url.endsWith("/licenses_v2/" + code + ".json"));
    return Response.json(rec);
  });
  const s = { aura: { ...check, checked: start } };
  assert.equal(accountState(s, start).plan, "premium");
  assert.equal(priceFor("premium", true), 0);
  assert.equal(buy(s, "plus").cents, 500);
  assert.equal(buy(s, "enterprise").cents, 5999);
  assert.equal(accountState(s, start + 900000).plan, "free");
  assert.equal(
    accountState({ aura: { ...s.aura, expires: start } }, start).plan,
    "free",
  );
});
test("Anteprima pagamento senza addebiti e accesso ai dispositivi separato per ID", async () => {
  const env = {
    DEVICE_SESSIONS: JSON.stringify({
      other: { nativeIOS: { url: "https://example.invalid" } },
    }),
  };
  const s = {};
  const q = buy(s, "enterprise");
  assert.equal(q.state, "draft");
  assert.equal(accountState(s, start).plan, "free");
  await assert.rejects(fulfill(new Request("https://example.org"), q, env), {
    status: 403,
  });
  await assert.rejects(
    remoteAction({ device: "nativeIOS", action: "open" }, env, { user }),
    { status: 403 },
  );
  await assert.rejects(
    remoteAction({ device: "desktop", action: "tap", x: 1.9, y: 0.4 }, env, {
      user,
    }),
    { status: 400 },
  );
});
