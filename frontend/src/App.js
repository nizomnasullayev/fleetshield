import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
import { useEffect } from "react";
import { useAuth } from "./auth";
import AppLayout from "./components/AppLayout";
import Activity from "./pages/Activity";
import Dashboard from "./pages/Dashboard";
import Documents from "./pages/Documents";
import Drivers from "./pages/Drivers";
import Landing from "./pages/Landing";
import { Login, Register } from "./pages/AuthPages";
import Reminders from "./pages/Reminders";
import Safety from "./pages/Safety";
import Trucks from "./pages/Trucks";
import { navigate, usePath } from "./router";
const APP_PAGES = {
    "/app": Dashboard,
    "/app/drivers": Drivers,
    "/app/trucks": Trucks,
    "/app/documents": Documents,
    "/app/safety": Safety,
    "/app/reminders": Reminders,
    "/app/activity": Activity,
};
export default function App() {
    const path = usePath().replace(/\/+$/, "") || "/";
    const { me, loading } = useAuth();
    const isApp = path === "/app" || path.startsWith("/app/");
    const isAuthPage = path === "/login" || path === "/register";
    // Redirects: the app needs a login; login/register pages skip ahead if already signed in.
    useEffect(() => {
        if (loading)
            return;
        if (isApp && !me)
            navigate("/login", true);
        else if (isAuthPage && me)
            navigate("/app", true);
    }, [loading, me, isApp, isAuthPage]);
    if (loading)
        return _jsx("div", { className: "screen-center", children: "Loading\u2026" });
    if (isApp) {
        if (!me)
            return null;
        const Page = APP_PAGES[path];
        return _jsx(AppLayout, { path: path, children: Page ? _jsx(Page, {}) : _jsx(NotFound, {}) });
    }
    if (path === "/login")
        return _jsx(Login, {});
    if (path === "/register")
        return _jsx(Register, {});
    if (path === "/")
        return _jsx(Landing, {});
    return _jsx(NotFound, {});
}
function NotFound() {
    return (_jsxs("div", { className: "screen-center", children: [_jsx("h1", { children: "Page not found" }), _jsx("button", { className: "btn btn-primary", onClick: () => navigate("/"), children: "Go home" })] }));
}
