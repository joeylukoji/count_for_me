import { useMemo, useState } from "react";
import { download } from "../api/client";
import { cows as cowsApi, farms } from "../api/endpoints";
import type { Cow } from "../api/types";
import { PageTitle } from "../components/layout/AppShell";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { ErrorText, Field, formValues, Select } from "../components/ui/Field";
import { StatusBadge, Tone } from "../components/ui/StatusBadge";
import { useFarm } from "../context/FarmContext";
import { useApi } from "../hooks/useApi";
import { day, num } from "../lib/format";
import { CATEGORY, COW_STATUS, ID_STATUS, LOCALISATION } from "../lib/labels";

const ID_TONE: Record<string, Tone> = { identifie: "good", suggere: "warning", non_identifie: "serious" };

function History({ cow, onClose }: { cow: Cow; onClose: () => void }) {
  const { data = [] } = useApi(() => cowsApi.history(cow.id), [cow.id]);
  return (
    <Card title={`Historique de ${cow.tag} ${cow.name}`} action={<button onClick={onClose} className="text-xs text-stone-500">Fermer ✕</button>}>
      {data.length === 0 ? <p className="text-sm text-stone-500">Aucune observation.</p> : (
        <ul className="space-y-2 text-sm">{data.map(o => (
          <li key={o.id} className="flex items-center gap-3">
            {o.crop && <img src={o.crop} className="h-10 w-10 rounded object-cover" />}
            <span>{day(o.observed_at)}</span>
            <span className="text-stone-500">{o.lat != null ? `${o.lat.toFixed(5)}, ${o.lon!.toFixed(5)}` : "position inconnue"} ({LOCALISATION[o.loc_confidence]})</span>
          </li>))}</ul>
      )}
    </Card>
  );
}

export function RegistryPage() {
  const { farm } = useFarm();
  const { data: list = [], reload } = useApi(() => cowsApi.list(farm!.id), [farm!.id]);
  const [filter, setFilter] = useState<"actif" | "tous">("actif");
  const [q, setQ] = useState("");
  const [open, setOpen] = useState<Cow>();
  const [msg, setMsg] = useState<string>();
  const [error, setError] = useState<string>();
  const rows = useMemo(() => list
    .filter(c => filter === "tous" || c.status === "actif")
    .filter(c => `${c.tag} ${c.name} ${c.breed}`.toLowerCase().includes(q.toLowerCase()))
    .sort((a, b) => a.tag.localeCompare(b.tag)), [list, filter, q]);

  const run = async (fn: () => Promise<unknown>) => {
    try { setError(undefined); await fn(); await reload(); } catch (e) { setError((e as Error).message); }
  };
  const add = (e: React.FormEvent<HTMLFormElement>) => { const v = formValues(e); const f = e.currentTarget; run(async () => { await cowsApi.create({ ...v, farm: farm!.id }); f.reset(); }); };
  const importCsv = (file?: File) => file && run(async () => {
    const r = await farms.importRegistry(farm!.id, file);
    setMsg(`${r.created} ajouté(s), ${r.updated} mis à jour${r.errors.length ? ` — erreurs : ${r.errors.map(([l, m]) => `ligne ${l} (${m})`).join(", ")}` : ""}`);
  });
  const photo = (cow: Cow, file?: File) => file && run(() => { const fd = new FormData(); fd.append("photo", file); return cowsApi.update(cow.id, fd); });

  return (
    <>
      <PageTitle title="Registre des bovins" subtitle={`${list.filter(c => c.status === "actif").length} bovins actifs · âge, catégorie et UBT calculés automatiquement`}
        action={<div className="flex gap-2">
          <label className="cursor-pointer rounded-lg border border-stone-300 bg-white px-3 py-2 text-sm font-medium hover:bg-stone-50 dark:border-stone-700 dark:bg-stone-900">
            Importer CSV<input type="file" accept=".csv" className="hidden" onChange={e => importCsv(e.target.files?.[0])} /></label>
          <Button variant="secondary" onClick={() => download(`farms/${farm!.id}/registry/`, `registre_${farm!.name}.csv`)}>Exporter CSV</Button>
        </div>} />
      {msg && <p className="mb-4 text-sm text-emerald-700">{msg}</p>}
      <ErrorText>{error}</ErrorText>

      <Card title="Ajouter un bovin" className="mb-6">
        <form onSubmit={add} className="grid grid-cols-2 gap-3 md:grid-cols-7">
          <Field label="Identifiant *" name="tag" required placeholder="KAS-053" />
          <Field label="Nom" name="name" />
          <Field label="Race" name="breed" placeholder="Ankole" />
          <Select label="Sexe" name="sex" defaultValue=""><option value="">—</option><option value="F">Femelle</option><option value="M">Mâle</option></Select>
          <Field label="Naissance" name="birth_date" type="date" />
          <Field label="ou âge (ans)" name="age_years" type="number" step="0.5" min="0" />
          <div className="flex items-end"><Button className="w-full">Ajouter</Button></div>
        </form>
      </Card>

      {open && <div className="mb-6"><History cow={open} onClose={() => setOpen(undefined)} /></div>}

      <Card title={<div className="flex gap-3">
        <Select aria-label="Filtre" value={filter} onChange={e => setFilter(e.target.value as "actif" | "tous")}><option value="actif">Actifs</option><option value="tous">Tous (y compris sortis)</option></Select>
        <input aria-label="Recherche" placeholder="Rechercher…" value={q} onChange={e => setQ(e.target.value)} className="rounded-lg border border-stone-300 px-3 text-sm dark:border-stone-700 dark:bg-stone-900" />
      </div>}>
        <div className="overflow-x-auto">
          <table id="cows" className="w-full text-sm [&_td]:px-2 [&_th]:px-2">
            <thead><tr className="text-left text-xs text-stone-500">
              <th className="pb-2"></th><th>Identifiant</th><th>Catégorie</th><th>Âge</th><th>Race</th><th className="text-right">UBT</th><th>Identification</th><th>Statut</th><th></th>
            </tr></thead>
            <tbody>{rows.map(c => (
              <tr key={c.id} className="border-t border-stone-100 dark:border-stone-800">
                <td className="py-2 pr-2">
                  <label className="block h-9 w-9 cursor-pointer overflow-hidden rounded bg-stone-200 dark:bg-stone-800" title="Photo de référence (améliore la reconnaissance)">
                    {c.photo ? <img src={c.photo} className="h-full w-full object-cover" /> : <span className="grid h-full place-items-center text-xs text-stone-500">+📷</span>}
                    <input type="file" accept="image/*" className="hidden" onChange={e => photo(c, e.target.files?.[0])} />
                  </label>
                </td>
                <td><b>{c.tag}</b> <span className="text-stone-500">{c.name}</span></td>
                <td>{CATEGORY[c.category]}</td>
                <td className="tabular-nums">{c.age != null ? `${num(c.age)} an${c.age >= 2 ? "s" : ""}` : "—"}</td>
                <td>{c.breed || "—"}</td>
                <td className="text-right tabular-nums">{num(c.ubt)}</td>
                <td><StatusBadge tone={ID_TONE[c.id_status]} label={ID_STATUS[c.id_status]} /></td>
                <td>
                  <Select aria-label={`Statut de ${c.tag}`} value={c.status} onChange={e => run(() => cowsApi.update(c.id, { status: e.target.value as Cow["status"] }))}>
                    {Object.entries(COW_STATUS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                  </Select>
                  {c.exit_date && <div className="text-xs text-stone-500">sortie le {day(c.exit_date)}</div>}
                </td>
                <td><button className="text-xs text-emerald-700 hover:underline dark:text-emerald-400" onClick={() => setOpen(c)}>Historique</button></td>
              </tr>
            ))}</tbody>
          </table>
        </div>
      </Card>
    </>
  );
}
