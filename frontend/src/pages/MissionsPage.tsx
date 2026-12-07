import { useNavigate } from "react-router-dom";
import { missions } from "../api/endpoints";
import { PageTitle } from "../components/layout/AppShell";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { Field, formValues, Select } from "../components/ui/Field";
import { StatusBadge, Tone } from "../components/ui/StatusBadge";
import { useFarm } from "../context/FarmContext";
import { useApi } from "../hooks/useApi";
import { day } from "../lib/format";
import { MISSION_STATUS } from "../lib/labels";

const TONE: Record<string, Tone> = { creee: "warning", en_cours: "warning", terminee: "good", erreur: "critical" };

export function MissionsPage() {
  const { farm } = useFarm();
  const nav = useNavigate();
  const { data: list = [] } = useApi(() => missions.list(farm!.id), [farm!.id]);
  const create = async (e: React.FormEvent<HTMLFormElement>) => {
    const m = await missions.create({ ...formValues(e), farm: farm!.id });
    nav(`/missions/${m.id}`);
  };
  return (
    <>
      <PageTitle title="Missions drone" subtitle="Un vol = une mission : importez les médias, l'IA compte et identifie, vous validez, vous certifiez." />
      <div className="grid gap-6 lg:grid-cols-3">
        <Card title="Nouvelle mission">
          <form onSubmit={create} className="space-y-3">
            <Field label="Nom" name="name" placeholder="Recensement de décembre" required />
            <Select label="Type d'inspection" name="type" defaultValue="recensement">
              <option value="recensement">Recensement</option><option value="audit">Audit (banque / assurance)</option>
              <option value="recherche">Recherche d'animaux</option>
              <option value="cartographie">Cartographie de parcelle (sans comptage)</option>
            </Select>
            <Field label="Date du vol" name="date" type="date" defaultValue={new Date().toISOString().slice(0, 10)} />
            <Button className="w-full">Créer et importer les médias</Button>
          </form>
        </Card>
        <Card title="Historique" className="lg:col-span-2">
          {list.length === 0 ? <p className="text-sm text-stone-500">Aucune mission.</p> : (
            <table className="w-full text-sm">
              <thead><tr className="text-left text-xs text-stone-500"><th className="pb-2">Date</th><th>Mission</th><th>Statut</th><th className="text-right">Bovins</th><th className="text-right">Certificat</th></tr></thead>
              <tbody>{list.map(m => (
                <tr key={m.id} onClick={() => nav(`/missions/${m.id}`)} className="cursor-pointer border-t border-stone-100 hover:bg-stone-50 dark:border-stone-800 dark:hover:bg-stone-800">
                  <td className="py-2">{day(m.date)}</td><td className="font-medium">{m.name}</td>
                  <td><StatusBadge tone={TONE[m.status]} label={MISSION_STATUS[m.status]} /></td>
                  <td className="text-right tabular-nums">{m.type === "cartographie" ? "carte" : m.detected_count}</td>
                  <td className="text-right">{m.certificate_hash ? "✓" : "—"}</td>
                </tr>
              ))}</tbody>
            </table>
          )}
        </Card>
      </div>
    </>
  );
}
