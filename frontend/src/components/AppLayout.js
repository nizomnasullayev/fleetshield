import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
import { useAuth } from "../auth";
import { Link, navigate } from "../router";
import { BellIcon, ChartIcon, ClipboardIcon, FileIcon, ListIcon, LogoutIcon, ShieldIcon, TruckIcon, UserIcon } from "./Icons";
const NAV = [
    { to: "/app", label: "Dashboard", icon: ChartIcon },
    { to: "/app/drivers", label: "Drivers", icon: UserIcon },
    { to: "/app/trucks", label: "Trucks", icon: TruckIcon },
    { to: "/app/documents", label: "Documents", icon: FileIcon },
    { to: "/app/safety", label: "Safety (FMCSA)", icon: ClipboardIcon },
    { to: "/app/reminders", label: "Reminders", icon: BellIcon },
    { to: "/app/activity", label: "Activity", icon: ListIcon },
];
export default function AppLayout({ path, children }) {
    const { me, logout } = useAuth();
    const signOut = () => {
        logout();
        navigate("/login");
    };
    return (_jsxs("div", { className: "app", children: [_jsxs("aside", { className: "sidebar", children: [_jsxs(Link, { to: "/app", className: "brand brand-light", children: [_jsx(ShieldIcon, { size: 26 }), _jsxs("span", { children: ["Fleet", _jsx("b", { children: "Shield" })] })] }), _jsx("nav", { className: "side-nav", children: NAV.map(({ to, label, icon: Icon }) => (_jsxs(Link, { to: to, className: path === to ? "active" : "", children: [_jsx(Icon, { size: 20 }), _jsx("span", { children: label })] }, to))) }), _jsxs("div", { className: "side-foot", children: [_jsxs("div", { className: "company", children: [_jsx("strong", { children: me?.company.name }), _jsx("small", { children: me?.company.dot_number ? `DOT ${me.company.dot_number}` : me?.user.email })] }), _jsxs("button", { type: "button", className: "side-logout", onClick: signOut, children: [_jsx(LogoutIcon, { size: 18 }), _jsx("span", { children: "Sign out" })] })] })] }), _jsx("main", { className: "app-main", children: children })] }));
}
export function PageHeader({ title, subtitle, action }) {
    return (_jsxs("header", { className: "page-head", children: [_jsxs("div", { children: [_jsx("h1", { children: title }), subtitle && _jsx("p", { children: subtitle })] }), action] }));
}
