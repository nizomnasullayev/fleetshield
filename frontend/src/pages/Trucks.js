import { jsx as _jsx, jsxs as _jsxs, Fragment as _Fragment } from "react/jsx-runtime";
import { useEffect, useState } from "react";
import { api } from "../api";
import { PageHeader } from "../components/AppLayout";
import Expiry from "../components/Expiry";
import Modal from "../components/Modal";
import { SearchIcon } from "../components/Icons";
import { formValues } from "../utils";
import { Legend } from "./Drivers";
export default function Trucks() {
    const [trucks, setTrucks] = useState(null);
    const [error, setError] = useState("");
    const [query, setQuery] = useState("");
    const [editing, setEditing] = useState(null);
    const load = () => api("/trucks")
        .then(setTrucks)
        .catch((e) => setError(e.message));
    useEffect(() => {
        load();
    }, []);
    const q = query.toLowerCase();
    const shown = (trucks ?? []).filter((t) => `${t.unit_number} ${t.vin ?? ""} ${t.make ?? ""} ${t.plate_number ?? ""}`.toLowerCase().includes(q));
    return (_jsxs(_Fragment, { children: [_jsx(PageHeader, { title: "Trucks", subtitle: "Registration, annual inspection and insurance for every unit.", action: _jsx("button", { className: "btn btn-primary", onClick: () => setEditing("new"), children: "Add truck" }) }), error && _jsx("div", { className: "form-error", children: error }), _jsxs("div", { className: "toolbar", children: [_jsxs("label", { className: "search", children: [_jsx(SearchIcon, { size: 18 }), _jsx("input", { placeholder: "Search by unit, VIN, make or plate", value: query, onChange: (e) => setQuery(e.target.value) })] }), _jsx(Legend, {})] }), _jsx("div", { className: "table-wrap", children: _jsxs("table", { className: "table", children: [_jsx("thead", { children: _jsxs("tr", { children: [_jsx("th", { children: "Unit" }), _jsx("th", { children: "Truck" }), _jsx("th", { children: "Plate" }), _jsx("th", { children: "Registration" }), _jsx("th", { children: "Annual inspection" }), _jsx("th", { children: "Insurance" }), _jsx("th", { children: "Status" })] }) }), _jsxs("tbody", { children: [trucks === null && (_jsx("tr", { children: _jsx("td", { colSpan: 7, className: "muted", children: "Loading\u2026" }) })), trucks && shown.length === 0 && (_jsx("tr", { children: _jsx("td", { colSpan: 7, className: "empty-row", children: trucks.length === 0 ? "No trucks yet. Click “Add truck” to add the first one." : "No matches." }) })), shown.map((t) => (_jsxs("tr", { className: "clickable", onClick: () => setEditing(t), children: [_jsx("td", { children: _jsxs("strong", { children: ["#", t.unit_number] }) }), _jsx("td", { children: [t.year, t.make, t.model].filter(Boolean).join(" ") || _jsx("span", { className: "muted", children: "\u2014" }) }), _jsx("td", { children: t.plate_number ? `${t.plate_number}${t.plate_state ? ` (${t.plate_state})` : ""}` : _jsx("span", { className: "muted", children: "\u2014" }) }), _jsx("td", { children: _jsx(Expiry, { date: t.registration_expiry }) }), _jsx("td", { children: _jsx(Expiry, { date: t.annual_inspection_due }) }), _jsx("td", { children: _jsx(Expiry, { date: t.insurance_expiry }) }), _jsx("td", { children: _jsx("span", { className: `tag tag-${t.status}`, children: t.status }) })] }, t.id)))] })] }) }), editing && (_jsx(TruckForm, { truck: editing === "new" ? null : editing, onClose: () => setEditing(null), onSaved: () => {
                    setEditing(null);
                    load();
                } }))] }));
}
function TruckForm({ truck, onClose, onSaved }) {
    const [error, setError] = useState("");
    const [busy, setBusy] = useState(false);
    const submit = async (e) => {
        e.preventDefault();
        const body = formValues(e.currentTarget);
        body.plate_state = body.plate_state.toUpperCase();
        body.vin = body.vin.toUpperCase();
        setBusy(true);
        setError("");
        try {
            if (truck)
                await api(`/trucks/${truck.id}`, { method: "PUT", body });
            else
                await api("/trucks", { method: "POST", body });
            onSaved();
        }
        catch (err) {
            setError(err.message);
            setBusy(false);
        }
    };
    const remove = async () => {
        if (!truck || !confirm(`Remove truck #${truck.unit_number}? Its documents will be kept.`))
            return;
        setBusy(true);
        try {
            await api(`/trucks/${truck.id}`, { method: "DELETE" });
            onSaved();
        }
        catch (err) {
            setError(err.message);
            setBusy(false);
        }
    };
    const v = (k) => String(truck?.[k] ?? "");
    return (_jsx(Modal, { title: truck ? `Edit truck #${truck.unit_number}` : "Add truck", onClose: onClose, children: _jsxs("form", { className: "form", onSubmit: submit, children: [_jsxs("div", { className: "form-row", children: [_jsxs("label", { children: ["Unit number", _jsx("input", { name: "unit_number", defaultValue: v("unit_number"), required: true, autoFocus: true })] }), _jsxs("label", { children: ["VIN", _jsx("input", { name: "vin", maxLength: 17, defaultValue: v("vin") })] })] }), _jsxs("div", { className: "form-row three", children: [_jsxs("label", { children: ["Year", _jsx("input", { name: "year", type: "number", min: 1950, max: 2100, defaultValue: v("year") })] }), _jsxs("label", { children: ["Make", _jsx("input", { name: "make", placeholder: "Freightliner", defaultValue: v("make") })] }), _jsxs("label", { children: ["Model", _jsx("input", { name: "model", placeholder: "Cascadia", defaultValue: v("model") })] })] }), _jsxs("div", { className: "form-row", children: [_jsxs("label", { children: ["Plate number", _jsx("input", { name: "plate_number", defaultValue: v("plate_number") })] }), _jsxs("label", { className: "narrow", children: ["State", _jsx("input", { name: "plate_state", maxLength: 2, placeholder: "TX", defaultValue: v("plate_state") })] })] }), _jsxs("div", { className: "form-row three", children: [_jsxs("label", { children: ["Registration expires", _jsx("input", { name: "registration_expiry", type: "date", defaultValue: v("registration_expiry") })] }), _jsxs("label", { children: ["Annual inspection due", _jsx("input", { name: "annual_inspection_due", type: "date", defaultValue: v("annual_inspection_due") })] }), _jsxs("label", { children: ["Insurance expires", _jsx("input", { name: "insurance_expiry", type: "date", defaultValue: v("insurance_expiry") })] })] }), _jsxs("label", { children: ["Status", _jsxs("select", { name: "status", defaultValue: truck?.status ?? "active", children: [_jsx("option", { value: "active", children: "Active" }), _jsx("option", { value: "inactive", children: "Inactive" })] })] }), error && _jsx("div", { className: "form-error", children: error }), _jsxs("div", { className: "form-actions", children: [truck && (_jsx("button", { type: "button", className: "btn btn-danger-ghost", onClick: remove, disabled: busy, children: "Remove" })), _jsx("span", { className: "spacer" }), _jsx("button", { type: "button", className: "btn btn-ghost", onClick: onClose, children: "Cancel" }), _jsx("button", { className: "btn btn-primary", disabled: busy, children: busy ? "Saving…" : "Save" })] })] }) }));
}
