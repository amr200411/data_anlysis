// Unicode yön yalıtımı (LRI…PDI): Arapça (RTL) metin içinde "$1,234" sırası bozulmaz
const iso = (s) => `\u2066${s}\u2069`;

export const usd = (v, digits = 0) =>
  v == null || Number.isNaN(v)
    ? "—"
    : iso(new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: digits }).format(v));

export const num = (v, digits = 0) =>
  v == null ? "—" : new Intl.NumberFormat("en-US", { maximumFractionDigits: digits }).format(v);

export const pct = (v) => (v == null ? "—" : `${(v * 100).toFixed(1)}%`);

export const compact = (v) =>
  v == null ? "" : new Intl.NumberFormat("en-US", { notation: "compact", maximumFractionDigits: 1 }).format(v);

export const today = () => new Date().toISOString().slice(0, 10);
