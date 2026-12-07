export const token = { get: () => localStorage.getItem("token"), set: (t: string | null) => (t ? localStorage.setItem("token", t) : localStorage.removeItem("token")) };

export const api = async (path: string, opts: RequestInit = {}) => {
  const headers: Record<string, string> = {};
  if (opts.body && !(opts.body instanceof FormData)) headers["Content-Type"] = "application/json";
  if (token.get()) headers["Authorization"] = `Token ${token.get()}`;
  const r = await fetch(`/api/${path}`, { ...opts, headers });
  if (r.status === 401) { token.set(null); location.reload(); }
  if (!r.ok) throw new Error(await r.text());
  return r.status === 204 ? null : r.json();
};
export const post = (p: string, b: object | FormData) => api(p, { method: "POST", body: b instanceof FormData ? b : JSON.stringify(b) });
