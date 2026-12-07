import { Fragment } from "react";
import { Link } from "react-router-dom";
import { alerts, farms } from "../api/endpoints";
import type { Dashboard } from "../api/types";
import { Button } from "../components/ui/Button";
import { BarList } from "../components/charts/BarList";
import { TrendChart } from "../components/charts/TrendChart";
import { PageTitle } from "../components/layout/AppShell";
import { Card } from "../components/ui/Card";
import { StatTile } from "../components/ui/StatTile";
import { StatusBadge, Tone } from "../components/ui/StatusBadge";
import { useFarm } from "../context/FarmContext";
import { useApi } from "../hooks/useApi";
import { day, money, num } from "../lib/format";

const STOCKING: Record<Dashboard["herd"]["stocking"]["status"], [Tone, string]> = {
  ok: ["good", "Charge adaptée"], attention: ["warning", "Proche de la capacité"],
  surcharge: ["critical", "Surpâturage"], inconnu: ["warning", "Superficie à renseigner"],
};
const gradeTone = (g: string): Tone => (g === "A" ? "good" : g === "B" ? "warning" : g === "C" ? "serious" : "critical");

function Meter({ pct, color }: { pct: number; color: string }) {
  return <div className="mt-3 h-1.5 w-full rounded-full bg-stone-200 dark:bg-stone-800">
    <div className="h-full rounded-full" style={{ width: `${Math.min(pct, 100)}%`, background: color }} /></div>;
}

function AuditBreakdown({ a }: { a: NonNullable<Dashboard["last_audit"]> }) {
  const rows = [
    ["Concordance du comptage", a.count_agreement_pct, `${a.detected} détectés / ${a.expected} attendus`],
    ["Identification individuelle", a.identification_pct, `${a.identified} animaux reconnus`],
    ["Qualité de localisation", a.localisation_pct, "positions estimées au sol"],
  ] as const;
  return (
    <ul className="space-y-4">
      {rows.map(([label, pct, hint]) => (
        <li key={label}>
          <div className="flex justify-between text-sm"><span>{label}</span><b className="tabular-nums">{pct} %</b></div>
          <Meter pct={pct} color="var(--series-1)" />
          <div className="mt-1 text-xs text-stone-500">{hint}</div>
        </li>
      ))}
    </ul>
  );
}

/** Alertes générées par les audits : l'éleveur les marque comme traitées après contrôle sur place. */
function OpenAlerts({ farmId, onChange }: { farmId: number; onChange: () => void }) {
  const { data: list = [], reload } = useApi(() => alerts.open(farmId), [farmId]);
  if (!list.length) return null;
  const resolve = async (id: number) => { await alerts.resolve(id); reload(); onChange(); };
  return (
    <Card title={`Alertes à traiter (${list.length})`} className="mt-6">
      <ul id="alerts" className="divide-y divide-stone-100 dark:divide-stone-800">
        {list.map(a => (
          <li key={a.id} className="flex flex-wrap items-center gap-3 py-2 text-sm">
            <StatusBadge tone={a.level} label={a.cow_tag ?? "Audit"} />
            <span className="min-w-0 flex-1">{a.message} <span className="text-xs text-stone-500">— {a.mission_name}</span></span>
            <Button variant="secondary" onClick={() => resolve(a.id)}>Marquer comme traitée</Button>
          </li>
        ))}
      </ul>
    </Card>
  );
}

export function DashboardPage() {
  const { farm } = useFarm();
  const { data: d, error, reload } = useApi(() => farms.dashboard(farm!.id), [farm!.id]);
  if (error) return <p className="text-red-700">{error}</p>;
  if (!d) return <p className="text-stone-500">Chargement…</p>;
  const { herd, last_audit: audit } = d;
  const [stTone, stLabel] = STOCKING[herd.stocking.status];

  return (
    <>
      <PageTitle title={d.farm.name} subtitle={audit ? `Dernier audit : ${audit.name} — ${day(audit.date)}` : "Aucun audit pour l'instant"}
                 action={<Link to="/missions" className="rounded-lg bg-emerald-700 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-800">+ Nouvelle mission drone</Link>} />

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-5">
        <StatTile label="Bovins actifs" value={herd.heads} hint={`${num(herd.ubt)} UBT`} />
        <StatTile label="Valeur estimée" value={money(herd.value.total, herd.value.currency)} hint="selon vos prix par catégorie" />
        <StatTile label="Charge du pâturage" value={herd.stocking.load_pct != null ? `${herd.stocking.load_pct} %` : "—"}
                  hint={herd.stocking.density != null ? `${num(herd.stocking.density)} UBT/ha · max ${num(herd.stocking.max_ubt)} UBT` : undefined}>
          <div className="mt-2"><StatusBadge tone={stTone} label={stLabel} /></div>
        </StatTile>
        <StatTile label="Indice de confiance" value={audit ? <>{audit.confidence_index}<span className="text-base text-stone-400">/100</span></> : "—"}>
          {audit && <div className="mt-2"><StatusBadge tone={gradeTone(audit.grade)} label={`Note ${audit.grade}`} /></div>}
        </StatTile>
        <StatTile label="À vérifier" value={d.at_risk.length} hint={`${d.open_alerts} alerte(s) ouverte(s)`}>
          {d.at_risk.some(r => r.level === "prioritaire") && <div className="mt-2"><StatusBadge tone="serious" label="Prioritaire" /></div>}
        </StatTile>
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-3">
        <Card title="Recensements : bovins attendus et détectés" className="lg:col-span-2">
          <TrendChart points={d.trend} xKey="date" series={[
            { key: "expected", label: "Attendus", color: "var(--series-1)" },
            { key: "detected", label: "Détectés", color: "var(--series-2)" },
          ]} />
        </Card>
        <Card title="Composition du troupeau">
          <BarList items={herd.composition.map(c => ({ label: c.label, value: c.count }))} />
        </Card>
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-3">
        <Card title="Animaux à vérifier" action={<Link to="/registre" className="text-xs text-emerald-700 hover:underline dark:text-emerald-400">Registre →</Link>}>
          {d.at_risk.length === 0 ? <p className="text-sm text-stone-500">Tous les animaux ont été vus lors du dernier vol.</p> : (
            <ul className="divide-y divide-stone-100 dark:divide-stone-800">
              {d.at_risk.map(r => (
                <li key={r.cow} className="flex items-center justify-between gap-2 py-2 text-sm">
                  <div><b>{r.tag}</b> {r.name && <span className="text-stone-500">{r.name}</span>}
                    <div className="text-xs text-stone-500">Vu pour la dernière fois : {day(r.last_seen)}</div></div>
                  <StatusBadge tone={r.level === "prioritaire" ? "serious" : "warning"}
                               label={r.level === "prioritaire" ? `${r.missed} vols manqués` : "1 vol manqué"} />
                </li>
              ))}
            </ul>
          )}
          <p className="mt-3 text-xs text-stone-500">Un animal non observé n'est pas déclaré perdu : il est à contrôler sur place.</p>
        </Card>
        <Card title="Détail du dernier audit">
          {audit ? <AuditBreakdown a={audit} /> : <p className="text-sm text-stone-500">Lancez une première mission.</p>}
        </Card>
        <Card title="Mouvements sur 12 mois">
          <dl className="grid grid-cols-2 gap-y-3 text-sm">
            <dt className="text-stone-500">Entrées</dt><dd className="text-right font-medium tabular-nums">+{herd.movements.entries}</dd>
            <dt className="text-stone-500">Sorties</dt><dd className="text-right font-medium tabular-nums">−{herd.movements.exits}</dd>
            {Object.entries(herd.movements.exits_by_reason).map(([k, v]) =>
              <Fragment key={k}><dt className="pl-3 text-xs text-stone-500">dont {k}</dt><dd className="text-right text-xs tabular-nums">{v}</dd></Fragment>)}
            <dt className="text-stone-500">Croît net</dt><dd className="text-right font-semibold tabular-nums">{herd.movements.growth_pct > 0 ? "+" : ""}{num(herd.movements.growth_pct)} %</dd>
            <dt className="text-stone-500">Mortalité</dt><dd className="text-right tabular-nums">{num(herd.movements.mortality_pct)} %</dd>
            <dt className="text-stone-500">Pertes</dt><dd className="text-right tabular-nums">{num(herd.movements.loss_pct)} %</dd>
          </dl>
        </Card>
      </div>
      <OpenAlerts farmId={farm!.id} onChange={reload} />
    </>
  );
}
