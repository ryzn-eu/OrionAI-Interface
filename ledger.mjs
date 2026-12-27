import { plans, priceFor, trialEnd, pack } from "./plans.js";
const italy = new Intl.DateTimeFormat("sv-SE", {
  timeZone: "Europe/Rome",
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
});
export const dayOf = (now) => italy.format(now);
export function accountState(row, now) {
  const trial = now < trialEnd,
    day = dayOf(now);
  const aura = row.aura?.expires > now && row.aura.checked + 900000 > now;
  const paid =
    row.membership?.expires > now && (!row.membership.discount || aura);
  const plan = paid ? row.membership.plan : aura ? "premium" : "free";
  const used =
    row.day === day ? row.used : { credits: 0, codex: 0, infinity: 0 };
  const quota = plans[plan];
  const remaining = {};
  for (const k of Object.keys(used))
    remaining[k] =
      trial || quota[k] == null ? null : Math.max(0, quota[k] - used[k]);
  return {
    day,
    trial,
    trialEnd,
    plan,
    aura: !!aura,
    auraLinked: !!row.aura,
    auraExpiry: row.aura?.expires || null,
    remaining,
    used,
    extra: row.extra || 0,
    subscriptionEnd: paid ? row.membership.expires : null,
  };
}
const error = (status, message) => ({ status, error: message });
// All mutations run in a single transaction on the account's own object.
export function updateLedger(row, op, now) {
  const a = accountState(row, now);
  row.used = a.used;
  row.day = a.day;
  row.holds ??= {};
  for (const [id, h] of Object.entries(row.holds))
    if (h.until <= now) {
      if (h.day === a.day && !h.extra)
        row.used[h.bucket] = Math.max(0, row.used[h.bucket] - h.amount);
      if (h.extra) row.extra += 1;
      delete row.holds[id];
    }
  const view = () => accountState(row, now);
  switch (op.action) {
    case "read":
      return view();
    case "link":
      row.aura = op.aura;
      return view();
    case "approveControl": {
      const session = row.native;
      if (
        !session?.pending ||
        session.ticket !== op.ticket ||
        session.device !== op.device ||
        session.pending.nonce !== op.nonce ||
        session.pending.until <= now ||
        session.until <= now
      )
        return {};
      const { pending } = session;
      delete session.pending;
      return { pending };
    }
    case "native":
      if (op.session !== undefined) row.native = op.session;
      return row.native || {};
    case "interrupt":
      if (row.session) row.session.epoch = (row.session.epoch || 0) + 1;
      return {};
    case "session":
      if (op.session && row.session) op.session.epoch = row.session.epoch;
      if (op.session !== undefined) row.session = op.session;
      return row.session || {};
    case "source":
      return row.aura || {};
    case "reserve": {
      const [bucket, amount] = op.cost;
      if (
        !["credits", "codex", "infinity"].includes(bucket) ||
        !Number.isSafeInteger(amount) ||
        amount < 1
      )
        return error(400, "Consumo non valido.");
      if (a.trial) return { trial: true };
      const left = view().remaining[bucket];
      let extra = false;
      if (left !== null && left < amount) {
        if (bucket === "infinity" && row.extra >= 1) {
          row.extra--;
          extra = true;
        } else
          return error(
            429,
            bucket === "codex" && a.plan !== "plus"
              ? "OrionCodex è incluso in Plus ed Enterprise."
              : bucket === "infinity"
                ? "Richieste Infinity esaurite. Consulta i piani e i pacchetti extra."
                : "Quota giornaliera insufficiente. Si rinnova a mezzanotte, ora italiana.",
          );
      }
      if (!extra) row.used[bucket] += amount;
      const id = crypto.randomUUID();
      row.holds[id] = {
        bucket,
        amount,
        extra,
        day: a.day,
        until: now + 15 * 60000,
      };
      return { id };
    }
    case "settle": {
      const h = row.holds[op.id];
      if (!h) return {};
      if (!op.success) {
        if (h.extra) row.extra += 1;
        else if (h.day === a.day)
          row.used[h.bucket] = Math.max(0, row.used[h.bucket] - h.amount);
      }
      delete row.holds[op.id];
      return {};
    }
    case "quote": {
      const sku = op.sku;
      if (!["premium", "plus", "enterprise", "pack"].includes(sku))
        return error(400, "Piano non valido.");
      const cents = priceFor(sku, a.aura);
      if (!cents) return error(409, "Premium è già incluso in Aura Più.");
      const quote = {
        id: crypto.randomUUID(),
        sku,
        cents,
        currency: "EUR",
        discount: sku === "plus" && a.aura,
        expires: now + 1800000,
        provider: "github",
        state: "draft",
      };
      row.quote = quote;
      return quote;
    }
    case "fulfill": {
      const q = row.quote;
      if (
        !q ||
        q.id !== op.id ||
        q.state !== "draft" ||
        q.expires <= now ||
        q.cents !== op.cents ||
        (q.discount && !a.aura) ||
        a.trial
      )
        return error(409, "Riepilogo non confermabile.");
      if (q.sku === "pack") row.extra = (row.extra || 0) + pack.units;
      else
        row.membership = {
          plan: q.sku,
          discount: q.discount,
          expires: now + 30 * 86400000,
        };
      q.state = "confirmed";
      return view();
    }
    default:
      return error(400, "Operazione non valida.");
  }
}
export class AccountLedger {
  constructor(ctx) {
    this.storage = ctx.storage;
  }
  async fetch(req) {
    const op = await req.json();
    const result = this.storage.transactionSync(() => {
      const row = this.storage.kv.get("account") || {};
      const result = updateLedger(row, op, Date.now());
      if (op.action !== "source" && op.action !== "read")
        this.storage.kv.put("account", row);
      return result;
    });
    return Response.json(result);
  }
}
export async function accountName(key) {
  const bytes = await crypto.subtle.digest(
    "SHA-256",
    new TextEncoder().encode(key),
  );
  return Array.from(new Uint8Array(bytes), (b) =>
    b.toString(16).padStart(2, "0"),
  ).join("");
}
export function ledger(env, name) {
  return async (op) => {
    const r = await env.ACCOUNTS.getByName(name).fetch(
      "https://ledger.internal/",
      { method: "POST", body: JSON.stringify(op) },
    );
    if (!r.ok) throw Error("Registro non disponibile");
    return await r.json();
  };
}
