import { ButtonHTMLAttributes } from "react";

const VARIANT = {
  primary: "bg-emerald-700 text-white hover:bg-emerald-800 disabled:bg-stone-300",
  secondary: "border border-stone-300 bg-white hover:bg-stone-50 dark:border-stone-700 dark:bg-stone-900 dark:hover:bg-stone-800",
};
export function Button({ variant = "primary", className = "", ...p }: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: keyof typeof VARIANT }) {
  return <button {...p} className={`rounded-lg px-3 py-2 text-sm font-medium transition disabled:cursor-not-allowed ${VARIANT[variant]} ${className}`} />;
}
