import { jsx as _jsx, jsxs as _jsxs, Fragment as _Fragment } from "react/jsx-runtime";
import { Fragment, useCallback, useEffect, useState } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import { PageHeader } from "../components/AppLayout";
import { ClipboardIcon, SearchIcon } from "../components/Icons";
import { formatDate, formatDateTime } from "../utils";
const money = (n) => (n ? `$${n.toLocaleString()}` : "None");
const pct = (n) => (n === null ? "—" : `${n}%`);
export default function Safety() {
    const { me, setCompany } = useAuth();
    const ownDot = me?.company.dot_number ?? "";
    const [input, setInput] = useState(ownDot);
    const [report, setReport] = useState(null);
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");
    const load = useCallback(async (dot, refresh = false) => {
        setLoading(true);
        setError("");
        try {
            setReport(await api(`/fmcsa/carrier/${encodeURIComponent(dot)}${refresh ? "?refresh=true" : ""}`));
        }
        catch (e) {
            setReport(null);
            setError(e.message);
        }
        finally {
            setLoading(false);
        }
    }, []);
    // Show the company's own record right away when we know its DOT number.
    useEffect(() => {
        if (ownDot)
            load(ownDot);
    }, [ownDot, load]);
    const submit = (e) => {
        e.preventDefault();
        const dot = input.replace(/\D/g, "");
        if (!dot)
            return setError("Enter a USDOT number.");
        load(dot);
    };
    const saveAsMine = async () => {
        if (!me || !report)
            return;
        try {
            const company = await api("/company", {
                method: "PUT",
                body: {
                    name: me.company.name,
                    dot_number: report.dot_number,
                    mc_number: me.company.mc_number || report.carrier.dockets[0] || null,
                },
            });
            setCompany(company);
        }
        catch (e) {
            setError(e.message);
        }
    };
    return (_jsxs(_Fragment, { children: [_jsx(PageHeader, { title: "Safety (FMCSA)", subtitle: "Public FMCSA record for a carrier: authority, insurance, roadside inspections and violations." }), _jsxs("form", { className: "toolbar dot-search", onSubmit: submit, children: [_jsxs("label", { className: "search", children: [_jsx(SearchIcon, { size: 18 }), _jsx("input", { inputMode: "numeric", placeholder: "USDOT number, e.g. 1234567", value: input, onChange: (e) => setInput(e.target.value), "aria-label": "USDOT number" })] }), _jsx("button", { className: "btn btn-primary", disabled: loading, children: loading ? "Looking up…" : "Look up" }), report && !report.is_mine && ownDot && (_jsx("button", { type: "button", className: "btn btn-ghost", onClick: () => { setInput(ownDot); load(ownDot); }, children: "Back to my company" }))] }), !ownDot && !report && !loading && !error && (_jsxs("div", { className: "panel empty", children: [_jsx(ClipboardIcon, { size: 40 }), _jsx("p", { children: "Enter your USDOT number to see your safety record. You can save it to your company afterwards so it opens here automatically." })] })), error && _jsx("div", { className: "form-error", children: error }), loading && !report && (_jsxs("p", { className: "muted", children: [_jsx("span", { className: "spinner spinner-inline" }), " Downloading from FMCSA. This takes a few seconds the first time."] })), report && (_jsxs("div", { className: loading ? "is-loading" : "", children: [report.warning && _jsx("div", { className: "notice", children: report.warning }), !report.is_mine && !ownDot && (_jsxs("div", { className: "scan-note save-dot", children: [_jsx("p", { children: "Is this your company?" }), _jsxs("button", { className: "btn btn-primary btn-small", onClick: saveAsMine, children: ["Save USDOT ", report.dot_number, " to my company"] })] })), _jsx(CarrierPanel, { r: report }), _jsx(InspectionStats, { r: report }), _jsxs("div", { className: "dash-grid safety-grid", children: [_jsx(BasicsPanel, { r: report }), _jsx(TopViolations, { r: report })] }), _jsx(InspectionsTable, { r: report }), _jsxs("p", { className: "source-note", children: ["Source: FMCSA Company Census, Licensing & Insurance and SMS inspection files (public data, the inspection files cover 24 months and are updated about once a month). Downloaded", " ", formatDateTime(report.fetched_at), ".", " ", _jsx("button", { className: "link-arrow link-button", onClick: () => load(report.dot_number, true), disabled: loading, children: "Refresh" })] })] }))] }));
}
function CarrierPanel({ r }) {
    const c = r.carrier;
    const facts = [
        ["USDOT", r.dot_number],
        ["MC / docket", c.dockets.join(", ") || "—"],
        ["Operation", [c.operation, c.classification].filter(Boolean).join(" · ") || "—"],
        ["Address", [c.street, c.city, [c.state, c.zip].filter(Boolean).join(" ")].filter(Boolean).join(", ") || "—"],
        ["Power units", c.power_units],
        ["Drivers", c.drivers],
        [
            "MCS-150 updated",
            _jsxs("span", { className: c.mcs150_overdue ? "expiry expiry-expired" : "expiry", children: [formatDate(c.mcs150_date), c.mcs150_overdue && " · update due"] }),
        ],
        ["Safety rating", c.safety_rating ? `${c.safety_rating} (${formatDate(c.safety_rating_date)})` : "Not rated"],
        ["Hazmat", c.hazmat ? "Yes" : "No"],
    ];
    return (_jsxs("section", { className: "panel carrier", children: [_jsxs("div", { className: "carrier-head", children: [_jsxs("div", { children: [_jsx("h2", { children: c.legal_name }), c.dba_name && _jsxs("p", { className: "muted", children: ["DBA ", c.dba_name] })] }), _jsxs("div", { className: "carrier-tags", children: [r.is_mine && _jsx("span", { className: "tag tag-update", children: "Your company" }), _jsxs("span", { className: `tag ${c.status === "Active" ? "tag-active" : "tag-delete"}`, children: ["USDOT ", c.status] })] })] }), _jsx("dl", { className: "facts", children: facts.map(([k, v]) => (_jsxs("div", { children: [_jsx("dt", { children: k }), _jsx("dd", { children: v })] }, k))) }), _jsx("h3", { className: "sub-title", children: "Operating authority & insurance" }), r.authority.length === 0 ? (_jsx("p", { className: "muted", children: "No operating authority on file (normal for private and intrastate carriers)." })) : (_jsx("div", { className: "table-wrap", children: _jsxs("table", { className: "table", children: [_jsx("thead", { children: _jsxs("tr", { children: [_jsx("th", { children: "Docket" }), _jsx("th", { children: "Authority" }), _jsx("th", { children: "Status" }), _jsx("th", { children: "Liability (BIPD) on file" }), _jsx("th", { children: "Required" }), _jsx("th", { children: "Cargo" }), _jsx("th", { children: "Bond" })] }) }), _jsx("tbody", { children: r.authority.map((a, i) => {
                                const short = a.status === "Active" && a.bipd_required > 0 && a.bipd_on_file < a.bipd_required;
                                return (_jsxs("tr", { children: [_jsx("td", { children: _jsx("strong", { children: a.docket ?? "—" }) }), _jsx("td", { children: a.type ?? "—" }), _jsx("td", { children: _jsx("span", { className: `tag ${a.status === "Active" ? "tag-active" : "tag-delete"}`, children: a.status }) }), _jsx("td", { className: short ? "text-danger" : "", children: money(a.bipd_on_file) }), _jsx("td", { children: money(a.bipd_required) }), _jsx("td", { children: a.cargo_on_file ? "On file" : "—" }), _jsx("td", { children: a.bond_on_file ? "On file" : "—" })] }, `${a.docket}-${i}`));
                            }) })] }) }))] }));
}
function InspectionStats({ r }) {
    const i = r.inspections;
    const range = i.first_date ? `${formatDate(i.first_date)} – ${formatDate(i.last_date)}` : "None in the last 24 months";
    return (_jsxs("div", { className: "stats stats-4", children: [_jsx(Tile, { value: i.total, label: "Inspections", sub: range }), _jsx(Tile, { value: pct(i.driver_oos_rate), label: "Driver out-of-service rate", sub: `${i.driver_oos} of ${i.driver_checked} driver inspections`, tone: i.driver_oos ? "warn" : undefined }), _jsx(Tile, { value: pct(i.vehicle_oos_rate), label: "Vehicle out-of-service rate", sub: `${i.vehicle_oos} of ${i.vehicle_checked} vehicle inspections`, tone: i.vehicle_oos ? "warn" : undefined }), _jsx(Tile, { value: r.violations_total, label: "Violations", sub: `on ${i.with_violations} inspection${i.with_violations === 1 ? "" : "s"}`, tone: r.violations_total ? "warn" : undefined })] }));
}
function Tile(props) {
    return (_jsxs("div", { className: `stat ${props.tone ? `stat-${props.tone}` : ""}`, children: [_jsx("span", { className: "stat-value", children: props.value }), _jsx("span", { className: "stat-label", children: props.label }), _jsx("small", { className: "stat-sub", children: props.sub })] }));
}
function BasicsPanel({ r }) {
    const max = Math.max(1, ...r.basics.map((b) => b.violations));
    return (_jsxs("section", { className: "panel", children: [_jsx("h2", { className: "panel-title", children: "Violations by category (BASIC)" }), r.basics.length === 0 ? (_jsx("p", { className: "muted", children: "No violations in the last 24 months." })) : (_jsx("ul", { className: "bars", children: r.basics.map((b) => (_jsxs("li", { children: [_jsxs("div", { className: "bar-label", children: [_jsx("span", { children: b.name }), _jsxs("b", { children: [b.violations, b.oos > 0 && _jsxs("small", { children: [" \u00B7 ", b.oos, " OOS"] })] })] }), _jsxs("div", { className: "bar", children: [_jsx("i", { style: { width: `${(b.violations / max) * 100}%` } }), _jsx("i", { className: "bar-oos", style: { width: `${(b.oos / max) * 100}%` } })] })] }, b.name))) })), r.basics.length > 0 && (_jsxs("div", { className: "legend bar-legend", children: [_jsx("span", { className: "key", children: "All violations" }), _jsx("span", { className: "key key-oos", children: "Out-of-service" })] }))] }));
}
function TopViolations({ r }) {
    return (_jsxs("section", { className: "panel", children: [_jsx("h2", { className: "panel-title", children: "Most common violations" }), r.top_violations.length === 0 ? (_jsx("p", { className: "muted", children: "Nothing to show." })) : (_jsx("ol", { className: "top-viol", children: r.top_violations.map((v) => (_jsxs("li", { children: [_jsxs("span", { className: "count", children: [v.count, "\u00D7"] }), _jsxs("div", { children: [_jsx("strong", { children: v.description || v.code }), _jsxs("small", { children: [v.code, " \u00B7 ", v.basic, v.oos > 0 && ` · ${v.oos} out-of-service`] })] })] }, v.code))) }))] }));
}
function InspectionsTable({ r }) {
    const [open, setOpen] = useState(null);
    const [onlyIssues, setOnlyIssues] = useState(false);
    const rows = r.recent.filter((i) => !onlyIssues || i.violations.length || i.driver_oos || i.vehicle_oos);
    return (_jsxs("section", { className: "inspections", children: [_jsxs("div", { className: "toolbar", children: [_jsx("h2", { className: "panel-title plain", children: "Roadside inspections" }), _jsxs("label", { className: "check", children: [_jsx("input", { type: "checkbox", checked: onlyIssues, onChange: (e) => setOnlyIssues(e.target.checked) }), "Only with violations"] })] }), _jsx("div", { className: "table-wrap", children: _jsxs("table", { className: "table", children: [_jsx("thead", { children: _jsxs("tr", { children: [_jsx("th", { children: "Date" }), _jsx("th", { children: "State" }), _jsx("th", { children: "Level" }), _jsx("th", { children: "Unit" }), _jsx("th", { className: "right", children: "Violations" }), _jsx("th", { children: "Result" })] }) }), _jsxs("tbody", { children: [rows.length === 0 && (_jsx("tr", { children: _jsx("td", { colSpan: 6, className: "empty-row", children: r.recent.length === 0 ? "No inspections in the last 24 months." : "No inspections with violations." }) })), rows.map((i) => (_jsxs(Fragment, { children: [_jsxs("tr", { className: i.violations.length ? "clickable" : "", onClick: () => i.violations.length && setOpen(open === i.id ? null : i.id), "aria-expanded": i.violations.length ? open === i.id : undefined, children: [_jsxs("td", { className: "nowrap", children: [_jsx("strong", { children: formatDate(i.date) }), i.report_number && _jsxs("span", { className: "sub", children: ["#", i.report_number] })] }), _jsx("td", { children: i.state ?? "—" }), _jsx("td", { className: "nowrap", children: i.level_name }), _jsxs("td", { children: [i.unit ?? "—", r.truck_matches[i.id] && _jsx("span", { className: "tag tag-update match", children: r.truck_matches[i.id] }), i.plate && _jsxs("span", { className: "sub", children: ["Plate ", i.plate] })] }), _jsx("td", { className: "right", children: i.violations.length ? (_jsx("span", { className: `toggle ${open === i.id ? "open" : ""}`, children: i.violations.length })) : ("0") }), _jsx("td", { children: _jsx(Result, { i: i }) })] }), open === i.id && (_jsx("tr", { className: "viol-row", children: _jsx("td", { colSpan: 6, children: _jsx("ul", { className: "viol-list", children: i.violations.map((v, n) => (_jsxs("li", { className: v.oos ? "is-oos" : "", children: [_jsxs("div", { children: [_jsx("strong", { children: v.description || v.code }), _jsxs("small", { children: [v.code, " \u00B7 ", v.basic, v.unit && ` · ${v.unit}`] })] }), v.oos && _jsx("span", { className: "tag tag-delete", children: "Out of service" })] }, n))) }) }) }))] }, i.id)))] })] }) }), r.inspections.total > r.recent.length && (_jsxs("p", { className: "muted small-note", children: ["Showing the latest ", r.recent.length, " of ", r.inspections.total, " inspections. The totals above count all of them."] }))] }));
}
function Result({ i }) {
    const oos = [i.driver_oos && "Driver", i.vehicle_oos && "Vehicle", i.hazmat_oos && "Hazmat"].filter(Boolean);
    if (oos.length)
        return _jsxs("span", { className: "tag tag-delete", children: [oos.join(" + "), " OOS"] });
    if (i.violations.length)
        return _jsx("span", { className: "tag tag-warn", children: "Violations" });
    return _jsx("span", { className: "tag tag-active", children: "Clean" });
}
