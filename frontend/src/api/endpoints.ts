import { form, get, patch, post } from "./client";
import type { Alert, Cow, Dashboard, Farm, MapData, Media, Mission, Report, Verification } from "./types";

export const auth = {
  login: (username: string, password: string) => post<{ token: string }>("auth/login/", { username, password }),
  register: (username: string, password: string) => post<{ token: string }>("auth/register/", { username, password }),
};
export const farms = {
  list: () => get<Farm[]>("farms/"),
  create: (f: Partial<Farm>) => post<Farm>("farms/", f),
  update: (id: number, f: Partial<Farm>) => patch<Farm>(`farms/${id}/`, f),
  dashboard: (id: number) => get<Dashboard>(`farms/${id}/dashboard/`),
  map: (id: number) => get<MapData>(`farms/${id}/map/`),
  importRegistry: (id: number, file: File) =>
    post<{ created: number; updated: number; errors: [number, string][] }>(`farms/${id}/registry/`, form({ file })),
};
export const cows = {
  list: (farm: number) => get<Cow[]>(`cows/?farm=${farm}`),
  create: (c: Partial<Cow>) => post<Cow>("cows/", c),
  update: (id: number, c: Partial<Cow> | FormData) => patch<Cow>(`cows/${id}/`, c),
  history: (id: number) => get<{ id: number; lat: number | null; lon: number | null; loc_confidence: string; crop: string | null; observed_at: string }[]>(`observations/?cow=${id}`),
};
export const missions = {
  list: (farm: number) => get<Mission[]>(`missions/?farm=${farm}`),
  get: (id: number) => get<Mission>(`missions/${id}/`),
  create: (m: Partial<Mission>) => post<Mission>("missions/", m),
  media: (id: number) => get<Media[]>(`media/?mission=${id}`),
  upload: (id: number, file: File) => post<Media>("media/", form({ mission: String(id), file })),
  telemetry: (id: number, file: File) => post<{ updated: number }>(`missions/${id}/telemetry/`, form({ file })),
  analyze: (id: number) => post<Mission>(`missions/${id}/analyze/`),
  acceptSuggestions: (id: number) => post<{ accepted: number }>(`missions/${id}/accept-suggestions/`),
  report: (id: number) => get<Report>(`missions/${id}/report/`),
  certify: (id: number) => post<{ hash: string; url: string }>(`missions/${id}/certify/`),
  assign: (observation: number, cow: number | null) => post(`observations/${observation}/assign/`, { cow }),
  reject: (observation: number, rejected = true) => post(`observations/${observation}/reject/`, { rejected }),
};
export const alerts = {
  open: (farm: number) => get<Alert[]>(`alerts/?mission__farm=${farm}&resolved=false`),
  resolve: (id: number) => patch<Alert>(`alerts/${id}/`, { resolved: true }),
};
export const publicApi = { verify: (hash: string) => get<Verification>(`public/certificates/${hash}/`) };
