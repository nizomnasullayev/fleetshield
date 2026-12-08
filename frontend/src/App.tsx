import { useEffect, type ComponentType } from "react";
import { useAuth } from "./auth";
import AppLayout from "./components/AppLayout";
import Activity from "./pages/Activity";
import Dashboard from "./pages/Dashboard";
import Documents from "./pages/Documents";
import Drivers from "./pages/Drivers";
import Landing from "./pages/Landing";
import { AcceptInvite, Login, Register } from "./pages/AuthPages";
import Reminders from "./pages/Reminders";
import Safety from "./pages/Safety";
import Team from "./pages/Team";
import Trucks from "./pages/Trucks";
import { navigate, usePath } from "./router";

const APP_PAGES: Record<string, ComponentType> = {
  "/app": Dashboard,
  "/app/drivers": Drivers,
  "/app/trucks": Trucks,
  "/app/documents": Documents,
  "/app/safety": Safety,
  "/app/reminders": Reminders,
  "/app/team": Team,
  "/app/activity": Activity,
};

export default function App() {
  const path = usePath().replace(/\/+$/, "") || "/";
  const { me, loading } = useAuth();
  const isApp = path === "/app" || path.startsWith("/app/");
  const isAuthPage = path === "/login" || path === "/register";

  // Redirects: the app needs a login; login/register pages skip ahead if already signed in.
  useEffect(() => {
    if (loading) return;
    if (isApp && !me) navigate("/login", true);
    else if (isAuthPage && me) navigate("/app", true);
  }, [loading, me, isApp, isAuthPage]);

  if (loading) return <div className="screen-center">Loading…</div>;

  if (isApp) {
    if (!me) return null;
    const Page = APP_PAGES[path];
    return <AppLayout path={path}>{Page ? <Page /> : <NotFound />}</AppLayout>;
  }
  if (path === "/login") return <Login />;
  if (path === "/register") return <Register />;
  if (path.startsWith("/invite/")) return <AcceptInvite token={decodeURIComponent(path.slice("/invite/".length))} />;
  if (path === "/") return <Landing />;
  return <NotFound />;
}

function NotFound() {
  return (
    <div className="screen-center">
      <h1>Page not found</h1>
      <button className="btn btn-primary" onClick={() => navigate("/")}>
        Go home
      </button>
    </div>
  );
}
