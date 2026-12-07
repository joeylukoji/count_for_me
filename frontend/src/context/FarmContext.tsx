import { createContext, ReactNode, useContext, useEffect, useState } from "react";
import { farms as farmsApi } from "../api/endpoints";
import type { Farm } from "../api/types";

interface Ctx { farms: Farm[]; farm?: Farm; select: (id: number) => void; reload: () => Promise<void>; ready: boolean }
const FarmContext = createContext<Ctx>(null!);
const KEY = "farm";

/** Exploitation courante partagée par toutes les pages (mémorisée entre les visites). */
export function FarmProvider({ children }: { children: ReactNode }) {
  const [farms, setFarms] = useState<Farm[]>([]);
  const [id, setId] = useState<number>(Number(localStorage.getItem(KEY)) || 0);
  const [ready, setReady] = useState(false);
  const reload = async () => { setFarms(await farmsApi.list()); setReady(true); };
  useEffect(() => { reload(); }, []);
  const farm = farms.find(f => f.id === id) ?? farms[0];
  const select = (i: number) => { localStorage.setItem(KEY, String(i)); setId(i); };
  return <FarmContext.Provider value={{ farms, farm, select, reload, ready }}>{children}</FarmContext.Provider>;
}
export const useFarm = () => useContext(FarmContext);
