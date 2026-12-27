import { githubProject } from "./github.mjs";
import { identity } from "./identity.mjs";
import { verifyAura } from "./aura.mjs";
import { accountName, ledger } from "./ledger.mjs";
import { cost, trialEnd } from "./plans.js";
const err = (status, message) =>
  Object.assign(Error(message), { status, public: message });
export async function resolveAccount(req, env, required = false) {
  const auth = req.headers.get("authorization");
  if (required && !auth)
    throw err(401, "Accedi a Orion con Google per continuare.");
  const user = auth ? await identity(auth) : null;
  const name = await accountName(
    user
      ? "uid:" + user.uid
      : "guest:" + (req.headers.get("cf-connecting-ip") || "unknown"),
  );
  const send = ledger(env, name);
  return { send, user, name };
}
async function refresh(account) {
  if (!account.user) return;
  const old = await account.send({ action: "source" });
  if (
    old.code &&
    old.expires > Date.now() &&
    old.checked + 900000 <= Date.now()
  ) {
    const aura = await verifyAura(
      { ...account.user, auraUid: old.auraUid },
      old.code,
      old.issuer,
      account.env,
    );
    await account.send({ action: "link", aura });
  }
}
export async function accountRequest(path, data, req, env) {
  const { send, user, name } = await resolveAccount(
    req,
    env,
    path !== "/api/usage",
  );
  if (path === "/api/aura") {
    if (data.unlink === true) return send({ action: "link", aura: null });
    const aura = await verifyAura(
      user,
      String(data.code || "")
        .trim()
        .toUpperCase(),
      data.issuer,
      env,
    );
    if (!aura)
      throw err(
        403,
        "La licenza non è attiva per questo account. Controlla l’origine e l’indirizzo email.",
      );
    return send({ action: "link", aura });
  }
  await refresh({ send, user, env });
  if (path === "/api/checkout") {
    const quote = await send({ action: "quote", sku: data.sku });
    if (quote.error) throw err(quote.status, quote.error);
    // An opaque private reference. No card data or GitHub identity leaves Orion.
    return { ...quote, reference: name + "." + quote.id };
  }
  return {
    ...(await send({ action: "read" })),
    signedIn: !!user,
    github: githubProject(env, user),
    devices: Object.keys(devices(env, user)),
  };
}
export function devices(env, user) {
  if (!env.DEVICE_SESSIONS || !user) return {};
  const entries = JSON.parse(env.DEVICE_SESSIONS);
  const assigned = Object.hasOwn(entries, user.uid) ? entries[user.uid] : {};
  return Object.fromEntries(
    Object.entries(assigned).filter(
      ([k, v]) =>
        ["linux", "nativeAndroid", "nativeIOS"].includes(k) &&
        v.url?.startsWith("https://") &&
        v.token &&
        Date.parse(v.expires) > Date.now(),
    ),
  );
}
export async function permit(req, env, data, known) {
  // No daily deductions during the open trial. Rate limiting is still applied.
  if (Date.now() < trialEnd) return async () => {};
  const account = known || (await resolveAccount(req, env));
  await refresh({ ...account, env });
  const h = await account.send({ action: "reserve", cost: cost(data) });
  if (h.error) throw err(h.status, h.error);
  return async (success) => {
    if (h.id) await account.send({ action: "settle", id: h.id, success });
  };
}
// Disabled until a private fulfillment workflow and server secret are configured.
export async function fulfill(req, data, env) {
  if (
    !env.GITHUB_FULFILLMENT_SECRET ||
    env.GITHUB_FULFILLMENT_SECRET.length < 32 ||
    req.headers.get("authorization") !==
      "Bearer " + env.GITHUB_FULFILLMENT_SECRET
  )
    throw err(403, "Pagamenti non attivi.");
  if (!/^[a-f0-9]{64}\.[a-f0-9-]{36}$/.test(data.reference))
    throw err(400, "Riferimento non valido.");
  const [name, id] = data.reference.split(".");
  const result = await ledger(
    env,
    name,
  )({ action: "fulfill", id, cents: data.cents });
  if (result.error) throw err(result.status, result.error);
  return { confirmed: true };
}
