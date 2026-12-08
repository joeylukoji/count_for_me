import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { openHtml } from "../api/client";
import { cows as cowsApi, missions } from "../api/endpoints";
import type { Report } from "../api/types";
import { PageTitle } from "../components/layout/AppShell";
import { FlightMap } from "../components/map/FlightMap";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { ErrorText, Select } from "../components/ui/Field";
import { StatTile } from "../components/ui/StatTile";
import { StatusBadge } from "../components/ui/StatusBadge";
import { useFarm } from "../context/FarmContext";
import { useApi } from "../hooks/useApi";
import { day } from "../lib/format";
import { LOCALISATION } from "../lib/labels";

const REVIEW_BELOW = 0.7;  // même seuil que le backend (CFM_REVIEW_BELOW)
const certainty = (o: Report["observations"][number]) => o.cow ? 1 : o.certainty ?? o.confidence;

const CENSUS_STEPS = ["Médias", "Analyse IA", "Validation", "Certificat"];
const MAPPING_STEPS = ["Photos", "Cartographie"];

function Steps({ steps, current }: { steps: string[]; current: number }) {
  return (
    <ol className="mb-6 flex flex-wrap gap-2">
      {steps.map((s, i) => (
        <li key={s} className={`flex items-center gap-2 rounded-full px-3 py-1 text-xs font-medium ${i < current ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300" : i === current ? "bg-emerald-700 text-white" : "bg-stone-200 text-stone-500 dark:bg-stone-800"}`}>
          {i < current ? "✓" : `${i + 1}.`} {s}
        </li>
      ))}
    </ol>
  );
}

function Validation({ report, onChange }: { report: Report; onChange: () => void }) {
  const { farm } = useFarm();
  const { data: herd = [] } = useApi(() => cowsApi.list(farm!.id), [farm!.id]);
  const pending = report.observations.filter(o => !o.cow && o.suggested_cow).length;
  const assign = async (obs: number, cow: string) => { await missions.assign(obs, cow ? Number(cow) : null); onChange(); };
  const reject = async (obs: number) => { await missions.reject(obs); onChange(); };
  // détections douteuses d'abord : ce sont elles que l'éleveur doit regarder
  const sorted = [...report.observations].sort((a, b) => certainty(a) - certainty(b));
  return (
    <Card title={`Identification des ${report.observations.length} animaux détectés`}
          action={pending > 0 && <Button onClick={async () => { await missions.acceptSuggestions(report.id); onChange(); }}>Valider les {pending} suggestions</Button>}>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {sorted.map(o => (
          <div key={o.id} className={`flex gap-3 rounded-lg border p-2 ${certainty(o) < REVIEW_BELOW ? "border-amber-400 dark:border-amber-600" : "border-stone-200 dark:border-stone-800"}`}>
            {o.crop ? <img src={o.crop} className="h-16 w-16 rounded object-cover" /> : <div className="h-16 w-16 rounded bg-stone-200 dark:bg-stone-800" />}
            <div className="min-w-0 flex-1 text-xs">
              <Select aria-label="Bovin" value={o.cow ?? ""} onChange={e => assign(o.id, e.target.value)}>
                <option value="">{o.suggested_tag ? `Suggestion : ${o.suggested_tag}` : "Non identifié"}</option>
                {herd.filter(c => c.status === "actif").map(c => <option key={c.id} value={c.id}>{c.tag}</option>)}
              </Select>
              <div className="mt-1 text-stone-500">bovin à {Math.round(certainty(o) * 100)} % · position {LOCALISATION[o.loc_confidence]}</div>
              {certainty(o) < REVIEW_BELOW && <div className="mt-1 flex items-center gap-2">
                <StatusBadge tone="warning" label="À confirmer" />
                <button className="text-stone-500 underline hover:text-red-700" onClick={() => reject(o.id)}>Pas un bovin</button>
              </div>}
            </div>
          </div>
        ))}
      </div>
    </Card>
  );
}

export function MissionPage() {
  const id = Number(useParams().id);
  const { data: mission, reload: reloadMission } = useApi(() => missions.get(id), [id]);
  const { data: media = [], reload: reloadMedia } = useApi(() => missions.media(id), [id]);
  const { data: report, reload: reloadReport } = useApi(() => missions.report(id), [id]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const [info, setInfo] = useState<string>();
  if (!mission || !report) return <p className="text-stone-500">Chargement…</p>;

  const done = mission.status === "terminee";
  const mapping = mission.type === "cartographie";  // vol de cartographie seule : ni comptage ni audit
  const step = mission.certificate_hash ? 4 : done ? 2 : media.length ? 1 : 0;
  const act = async (fn: () => Promise<unknown>) => {
    setBusy(true); setError(undefined);
    try { await fn(); await Promise.all([reloadMission(), reloadMedia(), reloadReport()]); } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  };
  const upload = (files: FileList | null) => act(async () => {
    for (const f of Array.from(files ?? [])) await missions.upload(id, f);
  });
  const m = report.metrics;
  const est = m.estimate;

  return (
    <>
      <PageTitle title={mission.name} subtitle={`Vol du ${day(mission.date)} · ${mission.type}`}
                 action={<Link to="/missions" className="text-sm text-emerald-700 hover:underline dark:text-emerald-400">← Missions</Link>} />
      <Steps steps={mapping ? MAPPING_STEPS : CENSUS_STEPS} current={step} />
      <ErrorText>{error}</ErrorText>

      <div className="grid gap-6 lg:grid-cols-3">
        <Card title="1. Médias du vol" className="lg:col-span-2">
          <label className="block cursor-pointer rounded-xl border-2 border-dashed border-stone-300 p-6 text-center text-sm text-stone-500 hover:border-emerald-600 dark:border-stone-700">
            <input type="file" multiple accept=".jpg,.jpeg,.png,.mp4,.mov" className="hidden" onChange={e => upload(e.target.files)} />
            Glisser ou choisir les photos / vidéos du drone (JPG, PNG, MP4, MOV)
            <div className="mt-1 text-xs">Avec un drone DJI compatible, l'application Android les envoie automatiquement.</div>
          </label>
          <div className="mt-3 flex flex-wrap gap-2">
            {media.map(x => x.kind === "video" && !x.annotated
              ? <video key={x.id} src={x.file} className="h-24 rounded" controls />
              : <img key={x.id} src={x.annotated || x.file} className="h-24 rounded object-cover" />)}
          </div>
          <label className="mt-3 block text-xs text-stone-500">Télémétrie GPS facultative (CSV : file,lat,lon,altitude,yaw,pitch){" "}
            <input type="file" accept=".csv" onChange={e => e.target.files?.[0] && act(async () => setInfo(`Télémétrie appliquée à ${(await missions.telemetry(id, e.target.files![0])).updated} média(s)`))} />
          </label>
          {info && <p className="mt-2 text-xs text-emerald-700">{info}</p>}
        </Card>
        <Card title={mapping ? "2. Cartographie" : "2. Analyse par l'IA"}>
          <p className="mb-4 text-sm text-stone-500">{mapping
            ? "Redressement des photos verticales et assemblage en orthophoto géoréférencée."
            : "Détection, comptage sans doublon, géolocalisation et suggestion d'identité pour chaque animal, puis cartographie du vol."}</p>
          <Button id="analyze" className="w-full" disabled={busy || !media.length} onClick={() => act(() => missions.analyze(id))}>
            {busy ? "Traitement en cours…" : done ? "Relancer" : `${mapping ? "Cartographier" : "Analyser"} ${media.length} média(s)`}
          </Button>
          {mission.status === "erreur" && <div className="mt-3"><StatusBadge tone="critical" label="Erreur d'analyse" /></div>}
        </Card>
      </div>

      {done && <>
        {!mapping && <div id="summary" className="mt-6 grid grid-cols-2 gap-4 lg:grid-cols-4">
          <StatTile label="Attendus (registre)" value={m.expected} />
          <StatTile label="Détectés" value={m.detected} hint={<>
            {m.gap ? `${m.gap > 0 ? "+" : ""}${m.gap} vs registre` : "conforme au registre"}
            {est && <div title={`Intervalle de confiance à 95 % : fausses détections possibles et animaux manqués (rappel mesuré ${Math.round(est.recall * 100)} %)${est.calibrated ? "" : " — modèle non calibré"}`}>
              entre {est.low} et {est.high} (95 %){est.review > 0 && ` · ${est.review} à confirmer`}</div>}
          </>} />
          <StatTile label="Identifiés" value={m.identified} hint={`${m.identification_pct} % du registre`} />
          <StatTile label="Indice de confiance" value={`${m.confidence_index}/100`} hint={`note ${m.grade}`} />
        </div>}
        <Card title="Carte du vol" className="mt-6"
              action={<Link to={`/carte?mission=${id}`} className="text-xs text-emerald-700 hover:underline dark:text-emerald-400">Carte du cheptel →</Link>}>
          <FlightMap mission={mission} media={media} observations={report.observations} />
          {mission.orthophoto && <p className="mt-2 text-xs text-stone-500">Photos du drone redressées et assemblées en orthophoto (précision : celle du GPS du drone, quelques mètres).</p>}
        </Card>
        {!mapping && <div className="mt-6 grid gap-6 lg:grid-cols-3">
          <div className="lg:col-span-2"><Validation report={report} onChange={reloadReport} /></div>
          <div className="space-y-6">
            <Card title="Non observés pendant ce vol">
              {report.not_observed.length === 0 ? <StatusBadge tone="good" label="Tout le registre a été vu" /> : (
                <ul className="flex flex-wrap gap-2">{report.not_observed.map(n =>
                  <li key={n.tag}><StatusBadge tone={n.level === "serious" ? "serious" : "warning"} label={n.tag} /></li>)}</ul>
              )}
            </Card>
            <Card title="4. Certificat et rapport">
              {report.certificate ? (
                <p className="mb-3 text-xs text-stone-500">Certifié le {day(report.certificate.issued_at)}.{" "}
                  <Link className="text-emerald-700 hover:underline" to={`/verify/${report.certificate.hash}`}>Page de vérification publique</Link></p>
              ) : <p className="mb-3 text-xs text-stone-500">Figez les résultats avec une empreinte vérifiable par un tiers (banque, assureur).</p>}
              <div className="flex flex-wrap gap-2">
                <Button disabled={busy} onClick={() => act(() => missions.certify(id))}>{report.certificate ? "Recertifier" : "Certifier l'audit"}</Button>
                <Button variant="secondary" onClick={() => openHtml(`missions/${id}/report/?export=html`)}>Exporter le rapport</Button>
              </div>
            </Card>
          </div>
        </div>}
      </>}
    </>
  );
}
