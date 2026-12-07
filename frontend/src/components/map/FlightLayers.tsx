import { useEffect } from "react";
import { CircleMarker, ImageOverlay, Polygon, useMap } from "react-leaflet";
import type { LatLng } from "../../api/types";

export const COVERAGE_COLOR = "#257de0";

/** Orthophoto d'un vol (photos du drone redressées et assemblées), recadre la carte dessus. */
export function Orthophoto({ url, bounds, fit = true }: { url: string; bounds: [LatLng, LatLng]; fit?: boolean }) {
  const map = useMap();
  useEffect(() => { if (fit) map.fitBounds(bounds, { padding: [16, 16] }); }, [map, url, fit]); // eslint-disable-line react-hooks/exhaustive-deps
  return <ImageOverlay url={url} bounds={bounds} zIndex={1} />;
}

/** Emprise au sol de chaque photo ; simple point de prise de vue si elle n'a pas pu être cartographiée. */
export function Footprints({ items }: { items: { lat: number | null; lon: number | null; footprint: LatLng[] | null }[] }) {
  return <>{items.map((m, i) => m.footprint
    ? <Polygon key={i} positions={m.footprint} pathOptions={{ color: COVERAGE_COLOR, weight: 1, fill: false, opacity: 0.35 }} />
    : m.lat != null && m.lon != null &&
      <CircleMarker key={i} center={[m.lat, m.lon]} radius={4} pathOptions={{ color: COVERAGE_COLOR, weight: 1, fillOpacity: 0.3 }} />)}</>;
}
