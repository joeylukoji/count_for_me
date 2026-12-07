import { useEffect, useState } from "react";
import { MapContainer, TileLayer, CircleMarker, Popup } from "react-leaflet";
import { api, post } from "./api";

type Any = Record<string, any>;
const pages = ["Tableau de bord", "Missions", "Carte", "Registre"] as const;

function Form({ fields, onSubmit }: { fields: string[]; onSubmit: (v: Any) => void }) {
  const [v, setV] = useState<Any>({});
  return (
    <form onSubmit={e => { e.preventDefault(); onSubmit(v); setV({}); }}>
      {fields.map(f => <input key={f} placeholder={f} value={v[f] ?? ""} onChange={e => setV({ ...v, [f]: e.target.value })} />)}
      <button>Ajouter</button>
    </form>
  );
}

function Report({ r }: { r: Any }) {
  return (
    <div>
      <p>{r.farm} — {r.mission} — {r.status}</p>
      <p>Enregistrés: {r.registered} | Détectés: {r.detected} | Identifiés: {r.identified} | Non identifiés: {r.unidentified}</p>
      <p>Non observés (à vérifier): {r.not_observed.join(", ") || "aucun"}</p>
      <ul>{r.alerts.map((a: Any, i: number) => <li key={i}>{a.message}</li>)}</ul>
    </div>
  );
}

function Dashboard() {
  const [d, setD] = useState<Any>();
  useEffect(() => { api("dashboard/").then(setD); }, []);
  if (!d) return null;
  return <div><p>Bovins: {d.cows} | Missions: {d.missions} | Alertes: {d.alerts}</p>{d.last_mission && <Report r={d.last_mission} />}</div>;
}

function Missions({ farm }: { farm: number }) {
  const [list, setList] = useState<Any[]>([]);
  const [sel, setSel] = useState<Any>({});
  const [media, setMedia] = useState<Any[]>([]);
  const [rep, setRep] = useState<Any>();
  const [busy, setBusy] = useState(false);
  const load = () => api(`missions/?farm=${farm}`).then(setList);
  useEffect(() => { load(); }, [farm]);
  useEffect(() => { if (sel.id) { api(`media/?mission=${sel.id}`).then(setMedia); api(`missions/${sel.id}/report/`).then(setRep); } }, [sel]);

  const upload = async (files: FileList | null) => {
    for (const f of Array.from(files ?? [])) {
      const fd = new FormData();
      fd.append("mission", sel.id); fd.append("file", f);
      fd.append("kind", f.type.startsWith("video") ? "video" : "image");
      await post("media/", fd);
    }
    setMedia(await api(`media/?mission=${sel.id}`));
  };
  const analyze = async () => { setBusy(true); try { setRep(await post(`missions/${sel.id}/analyze/`, {})); load(); } finally { setBusy(false); } };

  return (
    <div>
      <Form fields={["name", "type"]} onSubmit={v => post("missions/", { ...v, farm }).then(load)} />
      <ul>{list.map(m => <li key={m.id}><a href="#" onClick={() => setSel(m)}>{m.name}</a> — {m.status} — {m.detected_count} bovins</li>)}</ul>
      {sel.id && <div>
        <h3>{sel.name}</h3>
        <p>Drone SDK : via l'application Android (DJI MSDK V5). Sinon, importer :</p>
        <input type="file" multiple accept=".jpg,.jpeg,.png,.mp4,.mov" onChange={e => upload(e.target.files)} />
        <button disabled={busy || !media.length} onClick={analyze}>{busy ? "Analyse..." : "Lancer l'analyse"}</button>
        <div>{media.map(m => <img key={m.id} src={m.annotated || m.file} width={200} />)}</div>
        {rep && <Report r={rep} />}
      </div>}
    </div>
  );
}

function MapPage({ farm }: { farm?: Any }) {
  const [p, setP] = useState<Any>();
  const [q, setQ] = useState("");
  useEffect(() => { api("positions/").then(setP); }, []);
  const center: [number, number] = [farm?.lat ?? -11.66, farm?.lon ?? 27.48]; // Lubumbashi par défaut
  return (
    <div>
      <input placeholder="Rechercher identifiant" value={q} onChange={e => setQ(e.target.value)} />
      <MapContainer center={center} zoom={15} style={{ height: 500 }}>
        <TileLayer url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" attribution="© OpenStreetMap" />
        {p?.cows.filter((c: Any) => c.lat && c.tag.includes(q)).map((c: Any) =>
          <CircleMarker key={c.cow} center={[c.lat, c.lon]} radius={8} color="green">
            <Popup>{c.tag}<br />{new Date(c.at).toLocaleString()}<br />Position: {c.loc}</Popup>
          </CircleMarker>)}
        {!q && p?.unidentified.map((o: Any, i: number) =>
          <CircleMarker key={i} center={[o.lat, o.lon]} radius={5} color="orange">
            <Popup>Non identifié<br />{new Date(o.observed_at).toLocaleString()}<br />Position: {o.loc_confidence}</Popup>
          </CircleMarker>)}
      </MapContainer>
    </div>
  );
}

function Registry({ farm }: { farm: number }) {
  const [cows, setCows] = useState<Any[]>([]);
  const [hist, setHist] = useState<Any[]>();
  const load = () => api(`cows/?farm=${farm}`).then(setCows);
  useEffect(() => { load(); }, [farm]);
  const photo = async (id: number, f?: File) => {
    if (!f) return;
    const fd = new FormData(); fd.append("photo", f);
    await api(`cows/${id}/`, { method: "PATCH", body: fd }); load();
  };
  return (
    <div>
      <Form fields={["tag", "name", "breed", "sex"]} onSubmit={v => post("cows/", { ...v, farm }).then(load)} />
      <table><tbody>{cows.map(c => <tr key={c.id}>
        <td>{c.photo && <img src={c.photo} width={50} />}</td>
        <td>{c.tag}</td><td>{c.name}</td><td>{c.breed}</td><td>{c.sex}</td><td>{c.id_status}</td>
        <td><input type="file" accept="image/*" onChange={e => photo(c.id, e.target.files?.[0])} /></td>
        <td><button onClick={() => api(`observations/?cow=${c.id}`).then(setHist)}>Historique</button></td>
      </tr>)}</tbody></table>
      {hist && <ul>{hist.map(o => <li key={o.id}>{o.observed_at} — {o.lat ?? "?"}, {o.lon ?? "?"} ({o.loc_confidence})</li>)}</ul>}
    </div>
  );
}

export default function App() {
  const [page, setPage] = useState<(typeof pages)[number]>(pages[0]);
  const [farms, setFarms] = useState<Any[]>([]);
  const [farm, setFarm] = useState<Any>();
  const load = () => api("farms/").then(f => { setFarms(f); setFarm((cur: Any) => cur ?? f[0]); });
  useEffect(() => { load(); }, []);
  return (
    <div style={{ fontFamily: "sans-serif", padding: 16 }}>
      <h1>Counts_for_me</h1>
      <select value={farm?.id ?? ""} onChange={e => setFarm(farms.find(f => f.id == e.target.value))}>
        {farms.map(f => <option key={f.id} value={f.id}>{f.name} ({f.owner})</option>)}
      </select>
      <details><summary>Nouvelle exploitation</summary>
        <Form fields={["name", "owner", "lat", "lon", "area_ha"]} onSubmit={v => post("farms/", Object.fromEntries(Object.entries(v).filter(([, x]) => x !== ""))).then(load)} />
      </details>
      <nav>{pages.map(p => <button key={p} disabled={p === page} onClick={() => setPage(p)}>{p}</button>)}</nav>
      <hr />
      {page === "Tableau de bord" && <Dashboard />}
      {farm && page === "Missions" && <Missions farm={farm.id} />}
      {page === "Carte" && <MapPage farm={farm} />}
      {farm && page === "Registre" && <Registry farm={farm.id} />}
    </div>
  );
}
