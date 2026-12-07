import { useState } from "react";

/** Barres horizontales d'une seule série (teinte séquentielle unique), bout de barre arrondi côté valeur. */
export function BarList({ items, format = String }: { items: { label: string; value: number }[]; format?: (n: number) => string }) {
  const [hover, setHover] = useState<number | null>(null);
  const max = Math.max(1, ...items.map(i => i.value));
  const total = items.reduce((s, i) => s + i.value, 0);
  return (
    <ul className="space-y-2.5">
      {items.map((it, k) => (
        <li key={it.label} onMouseEnter={() => setHover(k)} onMouseLeave={() => setHover(null)}
            title={`${it.label} : ${format(it.value)} (${Math.round((100 * it.value) / Math.max(total, 1))} %)`}>
          <div className="mb-1 flex justify-between text-xs">
            <span className="text-stone-600 dark:text-stone-400">{it.label}</span>
            <span className="font-medium tabular-nums">{format(it.value)}</span>
          </div>
          <div className="h-2.5 w-full">
            <div className="h-full rounded-r transition-opacity" style={{
              width: `${(it.value / max) * 100}%`, background: "var(--seq-bar)", opacity: hover === null || hover === k ? 1 : 0.45,
            }} />
          </div>
        </li>
      ))}
    </ul>
  );
}
