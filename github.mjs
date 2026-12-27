import { identity } from "./identity.mjs";
import { Buffer } from "node:buffer";
const fail = (status, message) =>
  Object.assign(Error(message), { status, public: message });
// One project file and one branch per account. Never proxy arbitrary URLs or headers.
export function githubProject(env, user) {
  if (!env.GITHUB_WORKSPACES || !user) return null;
  const entries = JSON.parse(env.GITHUB_WORKSPACES);
  if (!Object.hasOwn(entries, user.uid)) return null;
  const { repo, path, branch, token, write } = entries[user.uid];
  if (
    !/^[\w-]+\/[\w.-]+$/.test(repo) ||
    !/^([\w-]+\/)*[\w-]+\.html$/.test(path) ||
    !/^([\w-]+\/)*[\w-]+$/.test(branch) ||
    !token
  )
    return null;
  return { repo, path, branch, write: write === true };
}
export async function exchange(
  req,
  env,
  body,
  request = fetch,
  lookup = identity,
) {
  const user = await lookup(req.headers.get("authorization") || "");
  const project = githubProject(env, user);
  if (!project) throw fail(403, "Nessun file GitHub collegato a questo ID.");
  const { token } = JSON.parse(env.GITHUB_WORKSPACES)[user.uid];
  const { repo, path, branch, write } = project;
  const target = "https://api.github.com/repos/" + repo + "/contents/" + path;
  const options = {
    headers: {
      Authorization: "Bearer " + token,
      Accept: "application/vnd.github+json",
      "User-Agent": "Orion-OrionCodex",
      "Content-Type": "application/json",
    },
    redirect: "error",
    signal: AbortSignal.timeout(15000),
  };
  if (body.action === "read") {
    const r = await request(
      target + "?ref=" + encodeURIComponent(branch),
      options,
    );
    if (!r.ok)
      throw fail(502, "Non riesco ad aprire il file GitHub collegato.");
    const file = await r.json();
    if (file.type !== "file" || file.encoding !== "base64" || file.size > 65000)
      throw fail(400, "Il file collegato deve essere un HTML entro 65 kB.");
    return {
      html: Buffer.from(file.content, "base64").toString("utf8"),
      sha: file.sha,
    };
  }
  if (
    body.action !== "commit" ||
    !write ||
    body.confirm !== true ||
    typeof body.html !== "string" ||
    !/<html[ >]/i.test(body.html) ||
    Buffer.byteLength(body.html) > 65000 ||
    !/^([a-f0-9]{40}|[a-f0-9]{64})$/.test(body.sha)
  )
    throw fail(403, "Riapri il file e verifica i permessi di scrittura.");
  const response = await request(target, {
    ...options,
    method: "PUT",
    body: JSON.stringify({
      message: "Aggiorna il progetto da OrionCodex",
      content: Buffer.from(body.html).toString("base64"),
      sha: body.sha,
      branch,
    }),
  });
  if (!response.ok)
    throw fail(
      409,
      "Salvataggio non riuscito. Controlla se il file è stato aggiornato su GitHub.",
    );
  return { sha: (await response.json()).content.sha };
}
