import { createHmac } from "node:crypto";
export function publisher(env = process.env, request = fetch) {
  const {
    CLOUDFLARE_ACCOUNT_ID: id,
    CLOUDFLARE_API_TOKEN: token,
    ORION_DEPLOY_SECRET: key,
    ORION_PUBLISH_UIDS: users,
  } = env;
  if (
    !/^[a-f0-9]{32}$/i.test(id || "") ||
    !token ||
    !key ||
    key.length < 32 ||
    !users
  )
    return null;
  const allowed = new Set(
    users
      .split(",")
      .map((x) => x.trim())
      .filter(Boolean),
  );
  const quota = new Map();
  const check = (v, status) => {
    if (!v) throw Object.assign(Error(), { status });
  };
  return async (uid, { project, html, remove } = {}) => {
    check(allowed.has(uid), 403);
    check(typeof project === "string" && /^[a-f0-9-]{36}$/.test(project), 400);
    check(
      remove === true ||
        (typeof html === "string" &&
          html.length <= 130000 &&
          /<html[ >]/i.test(html)),
      400,
    );
    let q = quota.get(uid);
    if (!q || Date.now() > q.until)
      quota.set(uid, (q = { until: Date.now() + 3600000, count: 0 }));
    if (remove !== true) check(++q.count <= 12, 429);
    const name =
      "magicants-" +
      createHmac("sha256", key)
        .update(JSON.stringify([uid, project]))
        .digest("hex")
        .slice(0, 20);
    const api = async (path, method = "GET", body) => {
      const response = await request(
        "https://api.cloudflare.com/client/v4/accounts/" +
          id +
          "/workers/" +
          path,
        {
          method,
          headers: {
            Authorization: "Bearer " + token,
            ...(typeof body === "string"
              ? { "Content-Type": "application/json" }
              : {}),
          },
          body,
          signal: AbortSignal.timeout(30000),
        },
      );
      const result = await response.json();
      check(response.ok && result.success, 502);
      return result.result;
    };
    const path = "scripts/" + name;
    if (remove === true) {
      await api(path, "DELETE");
      return { removed: true };
    }
    const { subdomain } = await api("subdomain");
    check(/^[a-z0-9-]+$/.test(subdomain), 502);
    const headers = {
      "Content-Type": "text/html; charset=utf-8",
      "Content-Security-Policy":
        "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:; media-src data: blob:; font-src data:; form-action 'none'; frame-ancestors 'none'; base-uri 'none'",
      "X-Content-Type-Options": "nosniff",
      "Referrer-Policy": "no-referrer",
      "Cache-Control": "no-store",
      "X-Robots-Tag": "noindex",
    };
    const code =
      "export default { fetch(){return new Response(" +
      JSON.stringify(html) +
      ",{headers:" +
      JSON.stringify(headers) +
      "})} }";
    const form = new FormData();
    form.set(
      "metadata",
      JSON.stringify({
        main_module: "app.js",
        compatibility_date: "2025-01-01",
      }),
    );
    form.set(
      "app.js",
      new Blob([code], { type: "application/javascript+module" }),
      "app.js",
    );
    await api(path, "PUT", form);
    await api(
      path + "/subdomain",
      "POST",
      JSON.stringify({ enabled: true, previews_enabled: false }),
    );
    return { url: "https://" + name + "." + subdomain + ".workers.dev" };
  };
}
