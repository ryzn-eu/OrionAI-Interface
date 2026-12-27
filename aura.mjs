const issuers = { "horizon-id-core": "users", horizongls: "utenti_profilo" };
export const validCode = (code) =>
  typeof code === "string" && /^AURA-\d{1,12}-\d{1,12}-\d{1,5}$/.test(code);
export function validateLicense(record, code, owner, now) {
  return !!(
    record &&
    validCode(code) &&
    record.licenseKey === code &&
    record.status === "ATTIVO" &&
    !record.preactivation &&
    record.type === "Aura+ v2 Instant License" &&
    typeof record.uid === "string" &&
    /^[\w-]{1,128}$/.test(record.uid) &&
    (!owner.auraUid || record.uid === owner.auraUid) &&
    owner.email &&
    record.userEmail?.toLowerCase() === owner.email.toLowerCase() &&
    Date.parse(record.createdAt) <= now &&
    Date.parse(record.expiresAt) > now
  );
}
export async function verifyAura(owner, code, issuer, env, request = fetch) {
  if (!Object.hasOwn(issuers, issuer) || !validCode(code) || !owner.email)
    return null;
  const token =
    issuer === "horizongls"
      ? env.AURA_GLOBAL_READ_TOKEN
      : env.AURA_ID_READ_TOKEN;
  const r = await request(
    "https://" +
      issuer +
      "-default-rtdb.europe-west1.firebasedatabase.app/licenses_v2/" +
      code +
      ".json",
    {
      headers: token ? { Authorization: "Bearer " + token } : {},
      redirect: "error",
      cache: "no-store",
      signal: AbortSignal.timeout(6000),
    },
  );
  if (!r.ok)
    throw Object.assign(Error("Registro Aura non disponibile"), {
      status: 503,
    });
  const rec = await r.json(),
    now = Date.now();
  if (!validateLicense(rec, code, owner, now)) return null;
  return {
    code,
    issuer,
    auraUid: rec.uid,
    checked: now,
    expires: Date.parse(rec.expiresAt),
  };
}
