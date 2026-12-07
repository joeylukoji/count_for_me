/** Accès HTTP à l'API : jeton, erreurs lisibles, JSON ou FormData. */
const KEY = "token";
export const session = {
  token: () => localStorage.getItem(KEY),
  set: (t: string) => localStorage.setItem(KEY, t),
  clear: () => localStorage.removeItem(KEY),
};

export class ApiError extends Error {}

function message(body: unknown): string {
  if (typeof body === "string") return body.slice(0, 200);
  if (body && typeof body === "object") {
    const b = body as Record<string, unknown>;
    if (typeof b.detail === "string") return b.detail;
    return Object.entries(b).map(([k, v]) => `${k} : ${Array.isArray(v) ? v.join(", ") : v}`).join(" · ");
  }
  return "Erreur inconnue";
}

export async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers: Record<string, string> = {};
  if (init.body && !(init.body instanceof FormData)) headers["Content-Type"] = "application/json";
  const t = session.token();
  if (t) headers.Authorization = `Token ${t}`;
  const r = await fetch(`/api/${path}`, { ...init, headers });
  if (r.status === 401 && t) { session.clear(); location.assign("/login"); }
  const isJson = r.headers.get("content-type")?.includes("json");
  const body = isJson ? await r.json() : await r.text();
  if (!r.ok) throw new ApiError(message(body));
  return body as T;
}

export const get = <T>(p: string) => request<T>(p);
export const post = <T>(p: string, body?: object | FormData) =>
  request<T>(p, { method: "POST", body: body instanceof FormData ? body : JSON.stringify(body ?? {}) });
export const patch = <T>(p: string, body: object | FormData) =>
  request<T>(p, { method: "PATCH", body: body instanceof FormData ? body : JSON.stringify(body) });
export const form = (fields: Record<string, string | Blob>) => {
  const fd = new FormData();
  Object.entries(fields).forEach(([k, v]) => fd.append(k, v));
  return fd;
};

/** Fichiers protégés par jeton : téléchargement (CSV) ou ouverture dans un onglet (rapport HTML). */
async function authed(path: string) {
  const r = await fetch(`/api/${path}`, { headers: { Authorization: `Token ${session.token()}` } });
  if (!r.ok) throw new ApiError(await r.text());
  return r;
}
export async function download(path: string, filename: string) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(await (await authed(path)).blob());
  a.download = filename;
  a.click();
  URL.revokeObjectURL(a.href);
}
export async function openHtml(path: string) {
  const w = window.open();
  w?.document.write(await (await authed(path)).text());
  w?.document.close();
}
