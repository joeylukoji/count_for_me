import { useParams } from "react-router-dom";
import { publicApi } from "../api/endpoints";
import { StatusBadge } from "../components/ui/StatusBadge";
import { useApi } from "../hooks/useApi";
import { day } from "../lib/format";

/** Page publique : un tiers (banque, assureur, acheteur) vérifie un certificat d'audit sans compte. */
export function VerifyPage() {
  const { hash = "" } = useParams();
  const { data: v, error } = useApi(() => publicApi.verify(hash), [hash]);
  const d = v?.data;
  return (
    <div className="mx-auto max-w-xl p-6">
      <h1 className="text-xl font-semibold">Vérification d'un certificat d'audit</h1>
      <p className="mb-6 break-all text-xs text-stone-500">Empreinte SHA-256 : {hash}</p>
      {error && <StatusBadge tone="critical" label="Certificat inconnu" />}
      {v && d && (
        <div className="space-y-4 rounded-xl border border-stone-200 bg-white p-6 dark:border-stone-800 dark:bg-stone-900">
          <div className="flex flex-wrap gap-2">
            <StatusBadge tone={v.valid ? "good" : "critical"} label={v.valid ? "Certificat authentique" : "Certificat altéré"} />
            <StatusBadge tone={v.unchanged ? "good" : "warning"} label={v.unchanged ? "Données inchangées depuis l'émission" : "Données modifiées depuis l'émission"} />
          </div>
          <dl className="grid grid-cols-2 gap-3 text-sm">
            <dt className="text-stone-500">Exploitation</dt><dd className="font-medium">{d.farm}</dd>
            <dt className="text-stone-500">Mission</dt><dd>{d.mission} ({day(d.date)})</dd>
            <dt className="text-stone-500">Bovins attendus / détectés</dt><dd className="tabular-nums">{d.expected} / {d.detected}</dd>
            <dt className="text-stone-500">Identifiés individuellement</dt><dd className="tabular-nums">{d.identified}</dd>
            <dt className="text-stone-500">Indice de confiance</dt><dd className="font-semibold">{d.confidence_index}/100 — note {d.grade}</dd>
            <dt className="text-stone-500">Non observés</dt><dd>{d.not_observed.length ? d.not_observed.join(", ") : "aucun"}</dd>
            <dt className="text-stone-500">Émis le</dt><dd>{day(v.issued_at)}</dd>
          </dl>
        </div>
      )}
    </div>
  );
}
