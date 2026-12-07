import { useEffect, useState } from "react";
import { MapContainer, TileLayer, CircleMarker, Popup, Polygon, Polyline } from "react-leaflet";
import { api, post, token } from "./api";

type Any = Record<string, any>;
const pages = ["Tableau de bord", "Missions", "Carte", "Registre"] as const;
const clean = (v: Any) => Object.fromEntries(Object.entries(v).filter(([, x]) => x !== ""));

function Form({ fields, onSubmit, label = "Ajouter" }: { fields: string[]; onSubmit: (v: Any) => Promise<any> | void; label?: string }) {
  const [v, setV] = useState<Any>({});
  const [err, setErr] = useState("");
  return (
    <form onSubmit={async e => { e.preventDefault(); try { await onSubmit(clean(v)); setV({}); setErr(""); } catch (x: any) { setErr(x.message); } }}>
      {fields.map(f => <input key={f} name={f} placeholder={f} type={f === "password" ? "password" : "text"} value={v[f] ?? ""} onChange={e => setV({ ...v, [f]: e.target.value })} />)}
      <button>{label}</button> {err && <small style={{ color: "red" }}>{err}</small>}
    </form>
  );
}

function Login() {
  const go = (path: string) => async (v: Any) => { token.set((await post(path, v)).token); location.reload(); };
  return <div><h2>Connexion</h2><Form fields={["username", "password"]} label="Se connecter" onSubmit={go("auth/login/")} />
    <h3>Créer un compte</h3><Form fields={["username", "password"]} label="Créer" onSubmit={go("auth/register/")} /></div>;
}

function Report({ r, cows, onChange }: { r: Any; cows?: Any[]; onChange?: (r: Any) => void }) {
  const assign = async (o: number, cow: string) => {
    await post(`observations/${o}/assign/`, { cow: cow || null });
    onChange?.(await api(`missions/${r.id}/report/`));
  };
  return (
    <div>
      <p><b>{r.farm}</b> — {r.mission} — {new Date(r.date).toLocaleString()} — statut : {r.status}{" "}
        <a href={`/api/missions/${r.id}/report/?export=html`} onClick={async e => {
          e.preventDefault();
          const html = await fetch(`/api/missions/${r.id}/report/?export=html`, { headers: { Authorization: `Token ${token.get()}` } }).then(x => x.text());
          const w = window.open(); w?.document.write(html);
        }}>Exporter le rapport</a></p>
      <p id="summary">Enregistrés: {r.registered} | Détectés: {r.detected} | Identifiés: {r.identified} | Non identifiés: {r.unidentified}</p>
      <p>Non observés pendant cette mission (à vérifier) : {r.not_observed.join(", ") || "aucun"}</p>
      <ul>{r.alerts.map((a: Any, i: number) => <li key={i}>{a.message}</li>)}</ul>
      {cows && r.observations.length > 0 && <table><tbody>
        <tr><th>Détection</th><th>Position</th><th>Suggestion</th><th>Bovin validé</th></tr>
        {r.observations.map((o: Any) => <tr key={o.id}>
          <td>{o.crop && <img src={o.crop} height={50} />} {Math.round(o.confidence * 100)}%</td>
          <td>{o.lat ? `${o.lat.toFixed(5)}, ${o.lon.toFixed(5)}` : "?"} ({o.loc_confidence})</td>
          <td>{o.suggested_tag ? `${o.suggested_tag} (${o.match_score.toFixed(2)})` : "—"}</td>
          <td><select value={o.cow ?? ""} onChange={e => assign(o.id, e.target.value)}>
            <option value="">non identifié</option>
            {cows.map(c => <option key={c.id} value={c.id}>{c.tag}</option>)}
          </select></td>
        </tr>)}
      </tbody></table>}
      <div>{r.photos.map((p: string) => <img key={p} src={p} width={240} />)}</div>
    </div>
  );
}

function Dashboard({ farm }: { farm: number }) {
  const [d, setD] = useState<Any>();
  useEffect(() => { api(`dashboard/?farm=${farm}`).then(setD); }, [farm]);
  if (!d) return null;
  return <div><p id="kpi">Bovins enregistrés: {d.cows} | Missions: {d.missions} | Alertes: {d.alerts}</p>
    {d.last_mission ? <><h3>Dernier audit</h3><Report r={d.last_mission} /></> : <p>Aucune mission.</p>}</div>;
}

function Missions({ farm }: { farm: number }) {
  const [list, setList] = useState<Any[]>([]);
  const [sel, setSel] = useState<Any>({});
  const [media, setMedia] = useState<Any[]>([]);
  const [cows, setCows] = useState<Any[]>([]);
  const [rep, setRep] = useState<Any>();
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  const load = () => api(`missions/?farm=${farm}`).then(setList);
  useEffect(() => { load(); api(`cows/?farm=${farm}`).then(setCows); setSel({}); }, [farm]);
  useEffect(() => { if (sel.id) { api(`media/?mission=${sel.id}`).then(setMedia); api(`missions/${sel.id}/report/`).then(setRep); } }, [sel]);

  const upload = async (files: FileList | null) => {
    setMsg("");
    for (const f of Array.from(files ?? [])) {
      const fd = new FormData(); fd.append("mission", sel.id); fd.append("file", f);
      try { await post("media/", fd); } catch (e: any) { setMsg(`${f.name} : ${e.message}`); }
    }
    setMedia(await api(`media/?mission=${sel.id}`));
  };
  const telemetry = async (f?: File) => {
    if (!f) return;
    const fd = new FormData(); fd.append("file", f);
    setMsg(`Télémétrie appliquée à ${(await post(`missions/${sel.id}/telemetry/`, fd)).updated} média(s)`);
  };
  const analyze = async () => { setBusy(true); try { setRep(await post(`missions/${sel.id}/analyze/`, {})); load(); setMedia(await api(`media/?mission=${sel.id}`)); } finally { setBusy(false); } };

  return (
    <div>
      <h3>Nouvelle mission</h3>
      <Form fields={["name", "type"]} label="Créer" onSubmit={async v => { const m = await post("missions/", { ...v, farm }); await load(); setSel(m); }} />
      <ul>{list.map(m => <li key={m.id}><a href="#" onClick={e => { e.preventDefault(); setSel(m); }}>{m.name}</a> — {m.type} — {m.status} — {m.detected_count} bovins</li>)}</ul>
      {sel.id && <div>
        <h3>Mission : {sel.name}</h3>
        <p>Mode A : connecter le drone DJI via l'application Android (MSDK V5), les médias arrivent ici automatiquement.</p>
        <p>Mode B : importer les médias (JPG, PNG, MP4, MOV) <input id="media" type="file" multiple accept=".jpg,.jpeg,.png,.mp4,.mov" onChange={e => upload(e.target.files)} /></p>
        <p>Télémétrie GPS (CSV : file,lat,lon,altitude,yaw,pitch) <input type="file" accept=".csv" onChange={e => telemetry(e.target.files?.[0])} /></p>
        {msg && <p>{msg}</p>}
        <p>{media.length} média(s) <button id="analyze" disabled={busy || !media.length} onClick={analyze}>{busy ? "Analyse en cours..." : "Lancer l'analyse"}</button></p>
        <div>{media.map(m => m.kind === "video" && !m.annotated ? <video key={m.id} src={m.file} width={200} controls /> : <img key={m.id} src={m.annotated || m.file} width={200} />)}</div>
        {rep && <Report r={rep} cows={cows} onChange={setRep} />}
      </div>}
    </div>
  );
}

function MapPage({ farm }: { farm: Any }) {
  const [p, setP] = useState<Any>();
  const [q, setQ] = useState("");
  const [hist, setHist] = useState<Any>();
  useEffect(() => { api(`positions/?farm=${farm.id}`).then(setP); }, [farm.id]);
  const first = p?.cows.find((c: Any) => c.lat) ?? p?.unidentified[0];
  const center: [number, number] = farm.lat ? [farm.lat, farm.lon] : first ? [first.lat, first.lon] : [-11.66, 27.48];
  return (
    <div>
      <input placeholder="Rechercher identifiant" value={q} onChange={e => setQ(e.target.value)} />
      <small> vert : bovin identifié (dernière position) · orange : non identifié · bleu : couverture drone</small>
      {p && <MapContainer key={center.join()} center={center} zoom={16} style={{ height: 500 }}>
        <TileLayer url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" attribution="© OpenStreetMap" />
        {p.boundary && <Polygon positions={p.boundary} pathOptions={{ color: "black", fill: false }} />}
        {p.coverage.map((c: number[], i: number) => <CircleMarker key={"c" + i} center={c as [number, number]} radius={30} pathOptions={{ color: "blue", weight: 1 }} />)}
        {hist && <Polyline positions={hist.history} pathOptions={{ color: "green", dashArray: "4" }} />}
        {p.cows.filter((c: Any) => c.lat && c.tag.toLowerCase().includes(q.toLowerCase())).map((c: Any) =>
          <CircleMarker key={c.cow} center={[c.lat, c.lon]} radius={8} pathOptions={{ color: "green" }} eventHandlers={{ click: () => setHist(c) }}>
            <Popup>{c.tag}<br />Vu le {new Date(c.at).toLocaleString()}<br />Mission : {c.mission}<br />Position {c.loc}<br />{c.history.length} observation(s)</Popup>
          </CircleMarker>)}
        {!q && p.unidentified.map((o: Any) =>
          <CircleMarker key={o.id} center={[o.lat, o.lon]} radius={5} pathOptions={{ color: "orange" }}>
            <Popup>Non identifié<br />{new Date(o.observed_at).toLocaleString()}<br />Position {o.loc_confidence}</Popup>
          </CircleMarker>)}
      </MapContainer>}
      <p><small>Positions observées ponctuellement par drone — ce n'est pas un suivi GPS continu.</small></p>
    </div>
  );
}

function Registry({ farm }: { farm: number }) {
  const [cows, setCows] = useState<Any[]>([]);
  const [hist, setHist] = useState<Any>();
  const load = () => api(`cows/?farm=${farm}`).then(setCows);
  useEffect(() => { load(); }, [farm]);
  const patch = async (id: number, body: Any | FormData) => {
    await api(`cows/${id}/`, { method: "PATCH", body: body instanceof FormData ? body : JSON.stringify(body) }); load();
  };
  const photo = (id: number, f?: File) => { if (!f) return; const fd = new FormData(); fd.append("photo", f); patch(id, fd); };
  const edit = (c: Any, k: string) => { const v = prompt(k, c[k] ?? ""); if (v !== null) patch(c.id, { [k]: v || null }); };
  return (
    <div>
      <h3>Ajouter un bovin</h3>
      <Form fields={["tag", "name", "breed", "sex", "age_years", "birth_date"]} onSubmit={v => post("cows/", { ...v, farm }).then(load)} />
      <table id="cows"><tbody>
        <tr><th></th><th>Identifiant</th><th>Nom</th><th>Race</th><th>Sexe</th><th>Âge</th><th>Statut</th><th>Photo de référence</th><th></th></tr>
        {cows.map(c => <tr key={c.id}>
          <td>{c.photo && <img src={c.photo} width={50} />}</td>
          {["tag", "name", "breed", "sex", "age_years"].map(k => <td key={k} onDoubleClick={() => edit(c, k)} title="double-clic pour modifier">{c[k] ?? ""}</td>)}
          <td>{c.id_status}</td>
          <td><input type="file" accept="image/*" onChange={e => photo(c.id, e.target.files?.[0])} /></td>
          <td><button onClick={async () => setHist({ cow: c, obs: await api(`observations/?cow=${c.id}`) })}>Historique</button></td>
        </tr>)}
      </tbody></table>
      {hist && <div><h4>Historique de {hist.cow.tag}</h4>
        <ul>{hist.obs.map((o: Any) => <li key={o.id}>{new Date(o.observed_at).toLocaleString()} — {o.lat?.toFixed(5) ?? "?"}, {o.lon?.toFixed(5) ?? "?"} ({o.loc_confidence}) {o.crop && <img src={o.crop} height={40} />}</li>)}</ul>
        {!hist.obs.length && <p>Aucune observation.</p>}</div>}
    </div>
  );
}

export default function App() {
  const [page, setPage] = useState<(typeof pages)[number]>(pages[0]);
  const [farms, setFarms] = useState<Any[]>([]);
  const [farm, setFarm] = useState<Any>();
  const load = () => api("farms/").then(f => { setFarms(f); setFarm((cur: Any) => f.find((x: Any) => x.id === cur?.id) ?? f[0]); });
  useEffect(() => { if (token.get()) load(); }, []);
  if (!token.get()) return <div style={{ fontFamily: "sans-serif", padding: 16 }}><h1>Counts_for_me</h1><Login /></div>;
  return (
    <div style={{ fontFamily: "sans-serif", padding: 16 }}>
      <h1>Counts_for_me</h1>
      <p>Exploitation : <select id="farm" value={farm?.id ?? ""} onChange={e => setFarm(farms.find(f => f.id == e.target.value))}>
        {farms.map(f => <option key={f.id} value={f.id}>{f.name} ({f.owner})</option>)}
      </select> <button onClick={() => { token.set(null); location.reload(); }}>Déconnexion</button></p>
      <details open={!farms.length}><summary>Nouvelle exploitation</summary>
        <Form fields={["name", "owner", "lat", "lon", "area_ha"]} label="Créer" onSubmit={async v => { const f = await post("farms/", v); await load(); setFarm(f); }} />
      </details>
      {farm && <>
        <p><small>{farm.lat ? `Localisation : ${farm.lat}, ${farm.lon}` : "Localisation non définie"}{farm.area_ha ? ` — ${farm.area_ha} ha` : ""}</small></p>
        <nav>{pages.map(p => <button key={p} disabled={p === page} onClick={() => setPage(p)}>{p}</button>)}</nav>
        <hr />
        {page === "Tableau de bord" && <Dashboard farm={farm.id} />}
        {page === "Missions" && <Missions farm={farm.id} />}
        {page === "Carte" && <MapPage farm={farm} />}
        {page === "Registre" && <Registry farm={farm.id} />}
      </>}
    </div>
  );
}
