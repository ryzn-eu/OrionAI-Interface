// Plan prices and add-on amounts in euro cents. Midnight in Rome is 23:00 UTC in January.
export const trialEnd = Date.parse("2027-01-10T00:00:00+01:00");
export const plans = {
  free: { name: "Free", price: 0, credits: 30, codex: 0, infinity: 0 },
  premium: { name: "Premium", price: 799, credits: 200, codex: 0, infinity: 1 },
  plus: { name: "Plus", price: 1499, credits: 600, codex: 15, infinity: 5 },
  enterprise: {
    name: "Enterprise",
    price: 5999,
    credits: 2000,
    codex: null,
    infinity: 25,
  },
};
export const costs = {
  fast: 1,
  smart: 2,
  advance: 4,
  mostro: 6,
  image: 8,
  video: 30,
};
export const pack = { name: "10 richieste Infinity", price: 300, units: 10 };
export const priceFor = (sku, aura) =>
  sku === "pack"
    ? pack.price
    : aura && sku === "premium"
      ? 0
      : aura && sku === "plus"
        ? 500
        : plans[sku].price;
export const euros = (cents) =>
  new Intl.NumberFormat(globalThis.document?.documentElement?.lang || "it-IT", {
    style: "currency",
    currency: "EUR",
    minimumFractionDigits: cents % 100 ? 2 : 0,
  }).format(cents / 100);
export function cost(data) {
  if (data.mode === "codex") return ["codex", 1];
  if (["image", "video"].includes(data.mode))
    return ["credits", costs[data.mode]];
  if (data.key === "infinity") return ["infinity", 1];
  return ["credits", costs[data.key] * (data.debate === true ? 3 : 1)];
}
