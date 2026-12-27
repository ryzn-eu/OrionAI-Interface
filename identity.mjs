import { firebaseConfig } from "./firebase-config.js";
function requireValue(ok, status) {
  if (!ok) throw Object.assign(Error(), { status });
}
export async function identity(token) {
  requireValue(/^Bearer [\w.-]{60,8192}$/.test(token), 401);
  const r = await fetch(
    "https://identitytoolkit.googleapis.com/v1/accounts:lookup?key=" +
      firebaseConfig.apiKey,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ idToken: token.slice(7) }),
      signal: AbortSignal.timeout(8000),
    },
  );
  requireValue(r.ok, 401);
  const user = (await r.json()).users?.[0];
  requireValue(user?.emailVerified && !user.disabled && user.localId, 403);
  return { uid: user.localId, email: user.email };
}
export async function identify(token) {
  return (await identity(token)).uid;
}
