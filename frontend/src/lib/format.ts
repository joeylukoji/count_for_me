const nf = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 1 });
export const num = (n: number | null | undefined) => (n == null ? "—" : nf.format(n));
export const money = (n: number, currency: string) =>
  new Intl.NumberFormat("fr-FR", { style: "currency", currency, maximumFractionDigits: 0 }).format(n);
export const day = (d: string | null | undefined) => (d ? new Date(d).toLocaleDateString("fr-FR", { day: "numeric", month: "short", year: "numeric" }) : "—");
export const shortDay = (d: string) => new Date(d).toLocaleDateString("fr-FR", { day: "numeric", month: "short" });
