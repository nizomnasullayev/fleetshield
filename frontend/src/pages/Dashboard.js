import { jsx as _jsx, jsxs as _jsxs, Fragment as _Fragment } from "react/jsx-runtime";
import { useEffect, useState } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import { PageHeader } from "../components/AppLayout";
import { FileIcon, ShieldIcon, TruckIcon, UserIcon } from "../components/Icons";
import { Link } from "../router";
import { daysLabel, formatDate, formatDateTime } from "../utils";
const ALERT_LINK = {
    driver: "/app/drivers",
    truck: "/app/trucks",
    document: "/app/documents",
};
export default function Dashboard() {
    const { me } = useAuth();
    const [data, setData] = useState(null);
    const [recent, setRecent] = useState([]);
    const [error, setError] = useState("");
    useEffect(() => {
        Promise.all([api("/dashboard"), api("/activity?limit=6")])
            .then(([d, a]) => {
            setData(d);
            setRecent(a);
        })
            .catch((e) => setError(e.message));
    }, []);
    const firstName = me?.user.full_name.split(" ")[0] ?? "";
    return (_jsxs(_Fragment, { children: [_jsx(PageHeader, { title: `Hello, ${firstName}`, subtitle: "Here is what needs your attention today." }), error && _jsx("div", { className: "form-error", children: error }), !data && !error && _jsx("p", { className: "muted", children: "Loading\u2026" }), data && (_jsxs(_Fragment, { children: [_jsxs("div", { className: "stats", children: [_jsx(Stat, { label: "Active drivers", value: data.drivers, icon: _jsx(UserIcon, {}), to: "/app/drivers" }), _jsx(Stat, { label: "Active trucks", value: data.trucks, icon: _jsx(TruckIcon, {}), to: "/app/trucks" }), _jsx(Stat, { label: "Documents", value: data.documents, icon: _jsx(FileIcon, {}), to: "/app/documents" }), _jsx(Stat, { label: "Expired", value: data.expired, tone: data.expired ? "danger" : "ok", icon: _jsx(ShieldIcon, {}) }), _jsx(Stat, { label: `Due in ${data.window_days} days`, value: data.due_soon, tone: data.due_soon ? "warn" : "ok", icon: _jsx(ShieldIcon, {}) })] }), _jsxs("div", { className: "dash-grid", children: [_jsxs("section", { className: "panel", children: [_jsx("h2", { className: "panel-title", children: "Needs attention" }), data.alerts.length === 0 ? (_jsxs("div", { className: "empty", children: [_jsx(ShieldIcon, { size: 40 }), _jsxs("p", { children: ["All clear. Nothing expires in the next ", data.window_days, " days."] })] })) : (_jsx("ul", { className: "alert-list", children: data.alerts.map((a) => (_jsxs("li", { className: `alert-item alert-${a.status}`, children: [_jsxs("div", { children: [_jsx("strong", { children: a.name }), _jsxs("span", { children: [a.item, " ", a.status === "expired" ? "expired" : "expires", " ", daysLabel(a.days_left)] })] }), _jsxs("div", { className: "alert-side", children: [_jsx("small", { children: formatDate(a.due_date) }), _jsx(Link, { to: ALERT_LINK[a.kind], className: "link-arrow", children: "Open" })] })] }, `${a.kind}-${a.entity_id}-${a.item}`))) }))] }), _jsxs("section", { className: "panel", children: [_jsx("h2", { className: "panel-title", children: "Recent activity" }), recent.length === 0 ? (_jsx("p", { className: "muted", children: "No activity yet." })) : (_jsx("ul", { className: "timeline", children: recent.map((r) => (_jsxs("li", { children: [_jsx("span", { children: r.detail }), _jsxs("small", { children: [r.user_name, " \u00B7 ", formatDateTime(r.created_at)] })] }, r.id))) })), _jsx(Link, { to: "/app/activity", className: "link-arrow", children: "See all activity" })] })] }), data.drivers === 0 && data.trucks === 0 && (_jsxs("section", { className: "panel getting-started", children: [_jsx("h2", { className: "panel-title", children: "Get started in 3 steps" }), _jsxs("ol", { children: [_jsxs("li", { children: [_jsx(Link, { to: "/app/drivers", children: "Add your drivers" }), " with their CDL and medical card dates."] }), _jsxs("li", { children: [_jsx(Link, { to: "/app/trucks", children: "Add your trucks" }), " with registration, inspection and insurance dates."] }), _jsxs("li", { children: [_jsx(Link, { to: "/app/documents", children: "Upload documents" }), " so everything is in one place."] })] })] }))] }))] }));
}
function Stat(props) {
    const body = (_jsxs(_Fragment, { children: [_jsx("span", { className: "stat-icon", children: props.icon }), _jsx("span", { className: "stat-value", children: props.value }), _jsx("span", { className: "stat-label", children: props.label })] }));
    const cls = `stat ${props.tone ? `stat-${props.tone}` : ""}`;
    return props.to ? (_jsx(Link, { to: props.to, className: cls, children: body })) : (_jsx("div", { className: cls, children: body }));
}
