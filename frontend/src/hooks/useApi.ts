import { useCallback, useEffect, useState } from "react";

/** Charge une ressource et expose { data, error, loading, reload } ; rien n'est chargé si `load` vaut null. */
export function useApi<T>(load: (() => Promise<T>) | null, deps: unknown[]) {
  const [data, setData] = useState<T>();
  const [error, setError] = useState<string>();
  const [loading, setLoading] = useState(false);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const run = useCallback(load ?? (async () => undefined as T), deps);
  const reload = useCallback(async () => {
    if (!load) return;
    setLoading(true);
    try { setData(await run()); setError(undefined); } catch (e) { setError((e as Error).message); } finally { setLoading(false); }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [run]);
  useEffect(() => { reload(); }, [reload]);
  return { data, error, loading, reload, setData };
}
