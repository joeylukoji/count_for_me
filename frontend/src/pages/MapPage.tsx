import { useState } from "react";
import { CircleMarker, MapContainer, Polygon, Polyline, Popup, TileLayer } from "react-leaflet";
import { farms } from "../api/endpoints";
import type { MapData } from "../api/types";
import { PageTitle } from "../components/layout/AppShell";
import { Card } from "../components/ui/Card";
import { Field } from "../components/ui/Field";
import { useFarm } from "../context/FarmContext";
import { useApi } from "../hooks/useApi";
import { day } from "../lib/format";
import { LOCALISATION } from "../lib/labels";

const LUBUMBASHI: [number, number] = [-11.66, 27.48];

export function MapPage() {
  const { farm } = useFarm();
  const { data } = useApi(() => farms.map(farm!.id), [farm!.id]);
  const [q, setQ] = useState("");
  const [selected, setSelected] = useState<MapData["cows"][number]>();
  if (!data) return <p className="text-stone-500">Chargement…</p>;
  const cows = data.cows.filter(c => c.tag.toLowerCase().includes(q.toLowerCase()));
  const center = data.center ?? (cows[0] ? [cows[0].lat, cows[0].lon] as [number, number] : LUBUMBASHI);

  return (
    <>
      <PageTitle title="Carte du cheptel" subtitle="Dernières positions observées par drone — ce n'est pas un suivi GPS continu." />
      <div className="grid gap-6 lg:grid-cols-4">
        <Card className="lg:col-span-3">
          <MapContainer key={center.join()} center={center} zoom={15} className="h-[560px] rounded-lg">
            <TileLayer url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" attribution="© OpenStreetMap" />
            {data.boundary && <Polygon positions={data.boundary} pathOptions={{ color: "#191919", weight: 2, fill: false, dashArray: "6 4" }} />}
            {data.coverage.map((c, i) => <CircleMarker key={`c${i}`} center={c} radius={28} pathOptions={{ color: "#257de0", weight: 1, fillOpacity: 0.06 }} />)}
            {selected && <Polyline positions={selected.history} pathOptions={{ color: "#0aac23", weight: 2, dashArray: "4 4" }} />}
            {cows.map(c => (
              <CircleMarker key={c.cow} center={[c.lat, c.lon]} radius={6} eventHandlers={{ click: () => setSelected(c) }}
                            pathOptions={{ color: "#ffffff", weight: 2, fillColor: "#0aac23", fillOpacity: 1 }}>
                <Popup><b>{c.tag}</b><br />Vu le {day(c.date)} ({c.mission})<br />Position {LOCALISATION[c.loc]} · {c.history.length} observation(s)</Popup>
              </CircleMarker>
            ))}
            {!q && data.unidentified.map(o => (
              <CircleMarker key={o.id} center={[o.lat, o.lon]} radius={5} pathOptions={{ color: "#ffffff", weight: 2, fillColor: "#f47230", fillOpacity: 1 }}>
                <Popup>Animal non identifié (dernière mission)<br />Position {LOCALISATION[o.loc_confidence]}</Popup>
              </CircleMarker>
            ))}
          </MapContainer>
        </Card>
        <div className="space-y-4">
          <Card><Field label="Rechercher un identifiant" value={q} onChange={e => setQ(e.target.value)} placeholder="KAS-007" /></Card>
          <Card title="Légende">
            <ul className="space-y-2 text-sm">
              <li className="flex items-center gap-2"><span className="h-3 w-3 rounded-full" style={{ background: "#0aac23" }} />Bovin identifié ({data.cows.length})</li>
              <li className="flex items-center gap-2"><span className="h-3 w-3 rounded-full" style={{ background: "#f47230" }} />Non identifié ({data.unidentified.length})</li>
              <li className="flex items-center gap-2"><span className="h-3 w-3 rounded-full border border-[#257de0]" />Zone survolée</li>
              <li className="flex items-center gap-2"><span className="h-0 w-4 border-t-2 border-dashed border-stone-800 dark:border-stone-300" />Limites de l'exploitation</li>
            </ul>
          </Card>
          {selected && <Card title={`Déplacements de ${selected.tag}`}>
            <p className="text-sm text-stone-500">{selected.history.length} positions observées. Trait vert sur la carte : positions successives d'un vol à l'autre.</p>
          </Card>}
        </div>
      </div>
    </>
  );
}
