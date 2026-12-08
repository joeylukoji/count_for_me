export type Category = "veau" | "genisse" | "taurillon" | "vache" | "taureau" | "adulte" | "inconnu";
export type Level = "warning" | "serious" | "critical";
export type LatLng = [number, number];

export interface Farm {
  id: number; name: string; owner: string; lat: number | null; lon: number | null; area_ha: number | null;
  boundary: [number, number][] | null; capacity_ubt_ha: number; currency: string; prices: Partial<Record<Category, number>>;
}
export interface Cow {
  id: number; farm: number; tag: string; name: string; breed: string; sex: string; birth_date: string | null;
  age_years: number | null; weight_kg: number | null; photo: string | null; id_status: string;
  status: "actif" | "vendu" | "mort" | "perdu"; exit_date: string | null; age: number | null; category: Category; ubt: number;
}
export interface Mission {
  id: number; farm: number; name: string; type: string; status: "creee" | "en_cours" | "terminee" | "erreur";
  date: string; detected_count: number; certificate_hash: string; orthophoto: string | null; orthophoto_bounds: [LatLng, LatLng] | null;
}
export interface Media {
  id: number; file: string; kind: "image" | "video"; annotated: string | null; lat: number | null; lon: number | null; footprint: LatLng[] | null;
}
export interface Orthophoto { mission: number; name: string; date: string; url: string; bounds: [LatLng, LatLng] }
export interface Coverage { mission: number; lat: number; lon: number; footprint: LatLng[] | null }
/** Comptage avec intervalle de confiance à 95 % (fausses détections possibles et animaux manqués). */
export interface CountEstimate {
  count: number; expected: number; low: number; high: number; sure: number; review: number; recall: number; calibrated: boolean;
}
export interface Metrics {
  expected: number; detected: number; identified: number; gap: number; gap_pct: number | null;
  count_agreement_pct: number; identification_pct: number; localisation_pct: number; confidence_index: number; grade: string;
  estimate?: CountEstimate;
}
export interface ReportObservation {
  id: number; lat: number | null; lon: number | null; confidence: number; certainty: number | null; loc_confidence: string; cow: number | null;
  cow_tag: string | null; suggested_cow: number | null; suggested_tag: string | null; match_score: number | null; crop: string | null;
}
export interface Report {
  id: number; farm: string; owner: string; mission: string; type: string; date: string; status: Mission["status"];
  metrics: Metrics; not_observed: { tag: string; level: Level }[]; observations: ReportObservation[]; photos: string[];
  alerts: { kind: string; level: Level; message: string }[]; certificate: { hash: string; issued_at: string } | null;
}
export interface TrendPoint extends Metrics { mission: number; name: string; date: string }
export interface Dashboard {
  farm: { id: number; name: string; area_ha: number | null };
  herd: {
    heads: number; ubt: number; composition: { category: Category; label: string; count: number }[];
    value: { total: number; by_category: Record<string, number>; currency: string };
    stocking: { density: number | null; load_pct: number | null; max_ubt: number | null; status: "ok" | "attention" | "surcharge" | "inconnu" };
    movements: { entries: number; exits: number; net: number; growth_pct: number; mortality_pct: number; loss_pct: number; exits_by_reason: Record<string, number> };
  };
  trend: TrendPoint[]; last_audit: TrendPoint | null; missions: number; open_alerts: number;
  at_risk: { cow: number; tag: string; name: string; missed: number; level: "a_verifier" | "prioritaire"; last_seen: string | null }[];
}
export interface MapData {
  cows: { cow: number; tag: string; lat: number; lon: number; date: string; loc: string; mission: string; history: LatLng[] }[];
  unidentified: { id: number; lat: number; lon: number; loc_confidence: string }[];
  coverage: Coverage[]; orthophotos: Orthophoto[]; boundary: LatLng[] | null; center: LatLng | null;
}
export interface Alert { id: number; mission: number; mission_name: string; cow_tag: string | null; kind: string; level: Level; message: string; resolved: boolean }
export interface Verification { valid: boolean; unchanged: boolean; issued_at: string; hash: string; data: Record<string, any> }
