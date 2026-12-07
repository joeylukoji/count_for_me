import { CircleMarker, MapContainer, Popup, TileLayer } from "react-leaflet";
import type { LatLng, Media, Mission, ReportObservation } from "../../api/types";
import { LOCALISATION } from "../../lib/labels";
import { Footprints, Orthophoto } from "./FlightLayers";

/** Carte d'un vol : orthophoto, emprise des photos et animaux détectés (vert : identifié, orange : à identifier). */
export function FlightMap({ mission, media, observations }: { mission: Mission; media: Media[]; observations: ReportObservation[] }) {
  const located = observations.filter(o => o.lat != null && o.lon != null);
  const point = located[0] ?? media.find(m => m.lat != null && m.lon != null);
  const start: LatLng | undefined = mission.orthophoto_bounds?.[0] ?? (point ? [point.lat!, point.lon!] : undefined);
  if (!start) return <p className="text-sm text-stone-500">Aucune position GPS : importez la télémétrie du vol pour le cartographier.</p>;
  return (
    <MapContainer center={start} zoom={17} zoomSnap={0.25} maxZoom={21} className="h-[420px] rounded-lg">
      <TileLayer url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" attribution="© OpenStreetMap" maxNativeZoom={19} maxZoom={21} />
      {mission.orthophoto && mission.orthophoto_bounds && <Orthophoto url={mission.orthophoto} bounds={mission.orthophoto_bounds} />}
      <Footprints items={media} />
      {located.map(o => (
        <CircleMarker key={o.id} center={[o.lat!, o.lon!]} radius={5}
                      pathOptions={{ color: "#ffffff", weight: 2, fillColor: o.cow ? "#0aac23" : "#f47230", fillOpacity: 1 }}>
          <Popup>{o.cow_tag ?? (o.suggested_tag ? `Suggestion : ${o.suggested_tag}` : "Non identifié")}<br />Position {LOCALISATION[o.loc_confidence]}</Popup>
        </CircleMarker>
      ))}
    </MapContainer>
  );
}
