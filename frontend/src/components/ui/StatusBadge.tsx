/** Statut = couleur réservée + icône + libellé (jamais la couleur seule). */
const STYLE = {
  good: { icon: "✓", color: "var(--good)" },
  warning: { icon: "!", color: "var(--warning)" },
  serious: { icon: "▲", color: "var(--serious)" },
  critical: { icon: "✕", color: "var(--critical)" },
} as const;
export type Tone = keyof typeof STYLE;

export function StatusBadge({ tone, label }: { tone: Tone; label: string }) {
  const s = STYLE[tone];
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap rounded-full border border-stone-200 px-2 py-0.5 text-xs font-medium dark:border-stone-700">
      <span aria-hidden className="grid h-4 w-4 place-items-center rounded-full text-[10px] font-bold text-white" style={{ background: s.color }}>{s.icon}</span>
      {label}
    </span>
  );
}
