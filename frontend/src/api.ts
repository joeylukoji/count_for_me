export const api = async (path: string, opts: RequestInit = {}) => {
  const isForm = opts.body instanceof FormData;
  const r = await fetch(`/api/${path}`, { ...opts, headers: isForm || !opts.body ? {} : { "Content-Type": "application/json" } });
  if (!r.ok) throw new Error(await r.text());
  return r.status === 204 ? null : r.json();
};
export const post = (p: string, b: object | FormData) => api(p, { method: "POST", body: b instanceof FormData ? b : JSON.stringify(b) });
