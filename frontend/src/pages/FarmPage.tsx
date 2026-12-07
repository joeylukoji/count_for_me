import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { farms } from "../api/endpoints";
import type { Category, Farm } from "../api/types";
import { PageTitle } from "../components/layout/AppShell";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { ErrorText, Field, formValues } from "../components/ui/Field";
import { useFarm } from "../context/FarmContext";
import { CATEGORY } from "../lib/labels";

const PRICED: Category[] = ["veau", "genisse", "taurillon", "vache", "taureau"];
const DEFAULT_PRICE: Record<string, number> = { veau: 150, genisse: 400, taurillon: 450, vache: 600, taureau: 900 };

/** Création / paramètres de l'exploitation : localisation, superficie, capacité de charge, prix. */
export function FarmPage() {
  const { farm, reload, select } = useFarm();
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState<string>();
  const [saved, setSaved] = useState(false);
  const nav = useNavigate();
  const current = creating || !farm ? undefined : farm;

  const submit = async (e: React.FormEvent<HTMLFormElement>) => {
    const v = formValues(e);
    const prices: Record<string, number> = {};
    PRICED.forEach(c => { if (v[`price_${c}`] !== undefined) prices[c] = Number(v[`price_${c}`]); delete v[`price_${c}`]; });
    const body = { ...v, prices } as Partial<Farm>;
    try {
      const f = current ? await farms.update(current.id, body) : await farms.create(body);
      await reload(); select(f.id); setSaved(true); setError(undefined);
      if (!current) nav("/");
    } catch (x) { setError((x as Error).message); }
  };

  return (
    <>
      <PageTitle title={current ? "Exploitation" : "Nouvelle exploitation"} subtitle="Ces informations alimentent la charge du pâturage et la valeur du cheptel."
                 action={farm && <Button variant="secondary" onClick={() => setCreating(!creating)}>{creating ? "Annuler" : "+ Autre exploitation"}</Button>} />
      <form key={current?.id ?? "new"} onSubmit={submit} className="grid gap-6 lg:grid-cols-2">
        <Card title="Identité et localisation">
          <div className="grid grid-cols-2 gap-3">
            <Field label="Nom *" name="name" required defaultValue={current?.name} />
            <Field label="Propriétaire *" name="owner" required defaultValue={current?.owner} />
            <Field label="Latitude" name="lat" type="number" step="any" defaultValue={current?.lat ?? ""} placeholder="-11.66" />
            <Field label="Longitude" name="lon" type="number" step="any" defaultValue={current?.lon ?? ""} placeholder="27.48" />
            <Field label="Superficie (ha)" name="area_ha" type="number" step="any" min="0" defaultValue={current?.area_ha ?? ""} />
            <Field label="Capacité de charge (UBT/ha)" name="capacity_ubt_ha" type="number" step="0.05" min="0" defaultValue={current?.capacity_ubt_ha ?? 0.5} />
          </div>
          <p className="mt-3 text-xs text-stone-500">Repère : ≈ 0,5 UBT/ha en savane du Haut-Katanga en saison sèche. 1 UBT = un bovin de 250 kg.</p>
        </Card>
        <Card title="Prix de référence par catégorie">
          <div className="grid grid-cols-2 gap-3">
            <Field label="Devise" name="currency" defaultValue={current?.currency ?? "USD"} maxLength={3} />
            {PRICED.map(c => <Field key={c} label={CATEGORY[c]} name={`price_${c}`} type="number" min="0"
                                    defaultValue={current?.prices?.[c] ?? ""} placeholder={String(DEFAULT_PRICE[c])} />)}
          </div>
        </Card>
        <div className="flex items-center gap-3 lg:col-span-2">
          <Button>{current ? "Enregistrer" : "Créer l'exploitation"}</Button>
          {saved && <span className="text-sm text-emerald-700">Enregistré ✓</span>}
          <ErrorText>{error}</ErrorText>
        </div>
      </form>
    </>
  );
}
