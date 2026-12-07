import { InputHTMLAttributes, SelectHTMLAttributes } from "react";

const BASE = "w-full rounded-lg border border-stone-300 bg-white px-3 py-2 text-sm outline-none focus:border-emerald-600 focus:ring-2 focus:ring-emerald-600/20 dark:border-stone-700 dark:bg-stone-900";

export function Field({ label, ...p }: InputHTMLAttributes<HTMLInputElement> & { label: string }) {
  return <label className="block text-xs font-medium text-stone-600 dark:text-stone-400">{label}<input {...p} className={`mt-1 ${BASE}`} /></label>;
}
export function Select({ label, children, ...p }: SelectHTMLAttributes<HTMLSelectElement> & { label?: string }) {
  const el = <select {...p} className={`${label ? "mt-1" : ""} ${BASE}`}>{children}</select>;
  return label ? <label className="block text-xs font-medium text-stone-600 dark:text-stone-400">{label}{el}</label> : el;
}
export const ErrorText = ({ children }: { children?: string }) => (children ? <p role="alert" className="text-sm text-red-700 dark:text-red-400">{children}</p> : null);

/** Formulaire → objet ; les champs vides sont omis, les nombres convertis. */
export function formValues(e: React.FormEvent<HTMLFormElement>) {
  e.preventDefault();
  const out: Record<string, string | number> = {};
  new FormData(e.currentTarget).forEach((v, k) => {
    if (typeof v === "string" && v.trim() !== "") out[k] = (e.currentTarget.elements.namedItem(k) as HTMLInputElement).type === "number" ? Number(v) : v.trim();
  });
  return out;
}
