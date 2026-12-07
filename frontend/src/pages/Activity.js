import { jsx as _jsx, jsxs as _jsxs, Fragment as _Fragment } from "react/jsx-runtime";
import { useEffect, useState } from "react";
import { api } from "../api";
import { PageHeader } from "../components/AppLayout";
import { formatDateTime } from "../utils";
export default function Activity() {
    const [items, setItems] = useState(null);
    const [error, setError] = useState("");
    useEffect(() => {
        api("/activity?limit=200")
            .then(setItems)
            .catch((e) => setError(e.message));
    }, []);
    return (_jsxs(_Fragment, { children: [_jsx(PageHeader, { title: "Activity", subtitle: "Every change, who made it and when. Useful for audits." }), error && _jsx("div", { className: "form-error", children: error }), _jsx("div", { className: "table-wrap", children: _jsxs("table", { className: "table", children: [_jsx("thead", { children: _jsxs("tr", { children: [_jsx("th", { children: "When" }), _jsx("th", { children: "Who" }), _jsx("th", { children: "Action" }), _jsx("th", { children: "What happened" })] }) }), _jsxs("tbody", { children: [items === null && (_jsx("tr", { children: _jsx("td", { colSpan: 4, className: "muted", children: "Loading\u2026" }) })), items?.map((a) => (_jsxs("tr", { children: [_jsx("td", { className: "nowrap", children: formatDateTime(a.created_at) }), _jsx("td", { children: a.user_name }), _jsx("td", { children: _jsx("span", { className: `tag tag-${a.action}`, children: a.action }) }), _jsx("td", { children: a.detail })] }, a.id)))] })] }) })] }));
}
