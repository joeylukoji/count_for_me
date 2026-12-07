import { useState } from "react";
import { shortDay } from "../../lib/format";

export interface Series { key: string; label: string; color: string }
interface Props { points: Record<string, any>[]; xKey: string; series: Series[]; height?: number }

const W = 640, PAD = { l: 36, r: 88, t: 12, b: 28 };

/** Courbes sur un seul axe (même unité), survol avec réticule + infobulle, légende + étiquettes directes, vue tableau. */
export function TrendChart({ points, xKey, series, height = 220 }: Props) {
  const [hover, setHover] = useState<number | null>(null);
  const [table, setTable] = useState(false);
  if (!points.length) return <p className="text-sm text-stone-500">Aucune mission terminée pour l'instant.</p>;

  const H = height, iw = W - PAD.l - PAD.r, ih = H - PAD.t - PAD.b;
  // Courbes (pas de barres) : l'axe peut ne pas partir de 0 pour rendre lisibles des écarts de quelques têtes
  const values = points.flatMap(p => series.map(s => p[s.key] as number));
  const lo = Math.max(0, Math.floor((Math.min(...values) - 3) / 5) * 5);
  const hi = Math.max(lo + 5, Math.ceil((Math.max(...values) + 2) / 5) * 5);
  const x = (i: number) => PAD.l + (points.length === 1 ? iw / 2 : (i * iw) / (points.length - 1));
  const y = (v: number) => PAD.t + ih - ((v - lo) / (hi - lo)) * ih;
  const ticks = [lo, Math.round((lo + hi) / 2), hi];
  const last = points.length - 1;
  // Étiquettes directes en fin de courbe, écartées d'au moins 14 px pour ne jamais se chevaucher
  const labelY = series.map(s => y(points[last][s.key])).map((v, i, a) => ({ i, v })).sort((a, b) => a.v - b.v)
    .reduce<number[]>((acc, { i, v }) => { const prev = acc.length ? Math.max(...acc.filter(n => n !== undefined)) : -Infinity; acc[i] = Math.max(v, prev + 14); return acc; }, []);

  return (
    <div>
      <div className="mb-2 flex items-center justify-between">
        <ul className="flex gap-4 text-xs text-stone-600 dark:text-stone-400">
          {series.map(s => <li key={s.key} className="flex items-center gap-1.5"><span className="h-0.5 w-4 rounded" style={{ background: s.color }} />{s.label}</li>)}
        </ul>
        <button onClick={() => setTable(!table)} className="text-xs text-stone-500 underline-offset-2 hover:underline">{table ? "Graphique" : "Tableau"}</button>
      </div>
      {table ? (
        <table className="w-full text-sm tabular-nums">
          <thead><tr className="text-left text-xs text-stone-500"><th className="py-1">Mission</th>{series.map(s => <th key={s.key}>{s.label}</th>)}</tr></thead>
          <tbody>{points.map((p, i) => <tr key={i} className="border-t border-stone-100 dark:border-stone-800"><td className="py-1">{shortDay(p[xKey])}</td>{series.map(s => <td key={s.key}>{p[s.key]}</td>)}</tr>)}</tbody>
        </table>
      ) : (
        <div className="relative">
          <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label={`Évolution : ${series.map(s => s.label).join(", ")}`}
               onMouseLeave={() => setHover(null)}
               onMouseMove={e => {
                 const r = e.currentTarget.getBoundingClientRect();
                 const px = ((e.clientX - r.left) / r.width) * W;
                 let best = 0;
                 points.forEach((_, i) => { if (Math.abs(x(i) - px) < Math.abs(x(best) - px)) best = i; });
                 setHover(best);
               }}>
            {ticks.map(t => <g key={t}>
              <line x1={PAD.l} x2={W - PAD.r} y1={y(t)} y2={y(t)} stroke="var(--grid)" strokeWidth={1} />
              <text x={PAD.l - 6} y={y(t) + 4} textAnchor="end" fontSize={11} fill="var(--text-secondary)">{t}</text>
            </g>)}
            {points.map((p, i) => <text key={i} x={x(i)} y={H - 8} textAnchor="middle" fontSize={11} fill="var(--text-secondary)">{shortDay(p[xKey])}</text>)}
            {hover !== null && <line x1={x(hover)} x2={x(hover)} y1={PAD.t} y2={PAD.t + ih} stroke="var(--text-secondary)" strokeDasharray="3 3" strokeWidth={1} />}
            {series.map(s => <g key={s.key}>
              <polyline fill="none" stroke={s.color} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round"
                        points={points.map((p, i) => `${x(i)},${y(p[s.key])}`).join(" ")} />
              {points.map((p, i) => <circle key={i} cx={x(i)} cy={y(p[s.key])} r={hover === i ? 5 : 4} fill={s.color} stroke="var(--surface-1)" strokeWidth={2} />)}
              <text x={x(last) + 10} y={labelY[series.indexOf(s)] + 4} fontSize={11} fill="var(--text-primary)">{s.label} {points[last][s.key]}</text>
            </g>)}
          </svg>
          {hover !== null && (
            <div className="pointer-events-none absolute top-0 rounded-lg border border-stone-200 bg-white px-3 py-2 text-xs shadow-md dark:border-stone-700 dark:bg-stone-900"
                 style={{ left: `${(x(hover) / W) * 100}%`, transform: hover > last / 2 ? "translateX(calc(-100% - 12px))" : "translateX(12px)" }}>
              <div className="mb-1 font-medium">{points[hover].name ?? shortDay(points[hover][xKey])}</div>
              {series.map(s => <div key={s.key} className="flex items-center gap-2 tabular-nums">
                <span className="h-2 w-2 rounded-full" style={{ background: s.color }} />{s.label} <b className="ml-auto pl-3">{points[hover][s.key]}</b>
              </div>)}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
