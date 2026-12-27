// Expose only explicitly authorized commands from a disposable test session.
// The model never receives screenshots, driver credentials, element IDs or paths.
const fail = (status, message) =>
  Object.assign(Error(message), { status, public: message });
const stale = () =>
  fail(409, "Il comando è scaduto o lo schermo è cambiato. Ripeti la prova.");
export function testControls(config) {
  return Object.entries(config.testControls || {})
    .filter(
      ([label, id]) =>
        label.trim().length &&
        label.length <= 70 &&
        !/[\r\n]/.test(label) &&
        typeof id === "string" &&
        /^[a-zA-Z][a-zA-Z0-9_-]{0,80}$/.test(id),
    )
    .slice(0, 30);
}
async function locate(send, device, id) {
  const linux = device === "linux";
  const list = await send("/elements", {
    using: linux ? "css selector" : "accessibility id",
    value: linux ? '[data-testid="' + id + '"]' : id,
  });
  const element =
    list?.length === 1 && list[0]?.["element-6066-11e4-a52e-4f735466cecf"];
  if (
    typeof element !== "string" ||
    !/^[a-zA-Z0-9_.:-]{1,250}$/.test(element) ||
    element === "." ||
    element === ".."
  )
    throw stale();
  const path = "/element/" + encodeURIComponent(element);
  if (
    (await send(path + "/displayed")) !== true ||
    (await send(path + "/enabled")) !== true
  )
    throw stale();
  return path;
}
export async function planControl(send, config, d, ai) {
  const controls = testControls(config);
  if (!controls.length)
    throw fail(403, "Questo ambiente consente solo il controllo manuale.");
  if (typeof d.goal !== "string" || !d.goal.trim() || d.goal.length > 900)
    throw fail(400, "Descrivi la prova in massimo 900 caratteri.");
  const name = d.goal
    .trim()
    .replace(/^(?:premi|tocca|clicca) (?:su )?(?:il pulsante )?/i, "")
    .replace(/[.!]$/, "")
    .toLowerCase();
  let index = controls.findIndex(([label]) => label.toLowerCase() === name);
  if (index < 0) {
    const out = await ai.run("@cf/meta/llama-3.3-70b-instruct-fp8-fast", {
      temperature: 0,
      max_tokens: 12,
      messages: [
        {
          role: "system",
          content:
            "For the user's test, select exactly one appropriate button from the provided list. Reply only with its zero-based index. Reply NONE if unclear, outside the list, sensitive or destructive.",
        },
        {
          role: "user",
          content: JSON.stringify({
            goal: d.goal,
            buttons: controls.map(([label]) => label),
          }),
        },
      ],
    });
    const text = String(
      out.response || out.choices?.[0]?.message?.content || "",
    ).trim();
    if (/^\d{1,2}$/.test(text)) index = Number(text);
  }
  if (!controls[index])
    throw fail(422, "Nessun pulsante autorizzato corrisponde alla richiesta.");
  const [label, id] = controls[index];
  const path = await locate(send, d.device, id);
  return {
    label,
    id,
    path,
    nonce: crypto.randomUUID(),
    until: Date.now() + 45000,
  };
}
export async function pressControl(send, config, d, pending) {
  if (
    !pending ||
    pending.until <= Date.now() ||
    !testControls(config).some(
      ([label, id]) => pending.label === label && pending.id === id,
    )
  )
    throw stale();
  const path = await locate(send, d.device, pending.id);
  if (path !== pending.path || pending.until <= Date.now()) throw stale();
  await send(path + "/click", {});
  return ["Premuto · " + pending.label];
}
