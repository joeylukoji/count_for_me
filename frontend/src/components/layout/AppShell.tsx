import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { session } from "../../api/client";
import { useFarm } from "../../context/FarmContext";
import { Select } from "../ui/Field";

const NAV = [
  { to: "/", label: "Tableau de bord", icon: "▦" },
  { to: "/missions", label: "Missions drone", icon: "✈" },
  { to: "/carte", label: "Carte du cheptel", icon: "⌖" },
  { to: "/registre", label: "Registre", icon: "☰" },
  { to: "/exploitation", label: "Exploitation", icon: "⚙" },
];

export function AppShell() {
  const { farms, farm, select } = useFarm();
  const nav = useNavigate();
  return (
    <div className="min-h-screen md:grid md:grid-cols-[220px_1fr]">
      <aside className="border-b border-stone-200 bg-white p-4 md:min-h-screen md:border-b-0 md:border-r dark:border-stone-800 dark:bg-stone-900">
        <div className="mb-6">
          <div className="text-lg font-bold text-emerald-800 dark:text-emerald-400">Counts_for_me</div>
          <div className="text-xs text-stone-500">Chaque troupeau observé, chaque animal mieux suivi.</div>
        </div>
        {farms.length > 0 && (
          <Select aria-label="Exploitation" value={farm?.id} onChange={e => select(Number(e.target.value))}>
            {farms.map(f => <option key={f.id} value={f.id}>{f.name}</option>)}
          </Select>
        )}
        <nav className="mt-4 flex gap-1 overflow-x-auto md:flex-col">
          {NAV.map(n => (
            <NavLink key={n.to} to={n.to} end={n.to === "/"} className={({ isActive }) =>
              `flex items-center gap-2 whitespace-nowrap rounded-lg px-3 py-2 text-sm ${isActive ? "bg-emerald-50 font-medium text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300" : "text-stone-600 hover:bg-stone-100 dark:text-stone-400 dark:hover:bg-stone-800"}`}>
              <span aria-hidden className="w-4 text-center">{n.icon}</span>{n.label}
            </NavLink>
          ))}
        </nav>
        <button className="mt-6 text-xs text-stone-500 hover:underline" onClick={() => { session.clear(); nav("/login"); }}>Se déconnecter</button>
      </aside>
      <main className="mx-auto w-full max-w-6xl p-4 md:p-8"><Outlet /></main>
    </div>
  );
}

export const PageTitle = ({ title, subtitle, action }: { title: string; subtitle?: string; action?: React.ReactNode }) => (
  <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
    <div><h1 className="text-2xl font-semibold">{title}</h1>{subtitle && <p className="text-sm text-stone-500">{subtitle}</p>}</div>{action}
  </div>
);
