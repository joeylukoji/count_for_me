import { Navigate, Route, Routes } from "react-router-dom";
import { session } from "./api/client";
import { AppShell } from "./components/layout/AppShell";
import { FarmProvider, useFarm } from "./context/FarmContext";
import { DashboardPage } from "./pages/DashboardPage";
import { FarmPage } from "./pages/FarmPage";
import { LoginPage } from "./pages/LoginPage";
import { MapPage } from "./pages/MapPage";
import { MissionPage } from "./pages/MissionPage";
import { MissionsPage } from "./pages/MissionsPage";
import { RegistryPage } from "./pages/RegistryPage";
import { VerifyPage } from "./pages/VerifyPage";

/** Espace connecté : vérifié à chaque navigation (le jeton peut apparaître après la connexion). */
function Authenticated() {
  return session.token() ? <FarmProvider><AppShell /></FarmProvider> : <Navigate to="/login" replace />;
}

/** Pages qui exigent une exploitation : sinon, on envoie l'utilisateur la créer. */
function RequireFarm({ children }: { children: JSX.Element }) {
  const { farm, ready } = useFarm();
  if (!ready) return null;
  return farm ? children : <Navigate to="/exploitation" replace />;
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/verify/:hash" element={<VerifyPage />} />
      <Route element={<Authenticated />}>
        <Route index element={<RequireFarm><DashboardPage /></RequireFarm>} />
        <Route path="missions" element={<RequireFarm><MissionsPage /></RequireFarm>} />
        <Route path="missions/:id" element={<RequireFarm><MissionPage /></RequireFarm>} />
        <Route path="carte" element={<RequireFarm><MapPage /></RequireFarm>} />
        <Route path="registre" element={<RequireFarm><RegistryPage /></RequireFarm>} />
        <Route path="exploitation" element={<FarmPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
