import { jsx as _jsx, jsxs as _jsxs, Fragment as _Fragment } from "react/jsx-runtime";
import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import { PageHeader } from "../components/AppLayout";
import DropZone, { checkFiles } from "../components/DropZone";
import Expiry from "../components/Expiry";
import Modal from "../components/Modal";
import { SearchIcon, UserIcon } from "../components/Icons";
import { fillInputs, formatDate, formValues } from "../utils";
export default function Drivers() {
    const [drivers, setDrivers] = useState(null);
    const [error, setError] = useState("");
    const [query, setQuery] = useState("");
    const [editing, setEditing] = useState(null);
    const load = () => api("/drivers")
        .then(setDrivers)
        .catch((e) => setError(e.message));
    useEffect(() => {
        load();
    }, []);
    const q = query.toLowerCase();
    const shown = (drivers ?? []).filter((d) => `${d.first_name} ${d.last_name} ${d.cdl_number ?? ""} ${d.phone ?? ""}`.toLowerCase().includes(q));
    return (_jsxs(_Fragment, { children: [_jsx(PageHeader, { title: "Drivers", subtitle: "Keep CDL and medical card dates current. We flag anything expiring soon.", action: _jsx("button", { className: "btn btn-primary", onClick: () => setEditing("new"), children: "Add driver" }) }), error && _jsx("div", { className: "form-error", children: error }), _jsxs("div", { className: "toolbar", children: [_jsxs("label", { className: "search", children: [_jsx(SearchIcon, { size: 18 }), _jsx("input", { placeholder: "Search by name, CDL or phone", value: query, onChange: (e) => setQuery(e.target.value) })] }), _jsx(Legend, {})] }), _jsx("div", { className: "table-wrap", children: _jsxs("table", { className: "table", children: [_jsx("thead", { children: _jsxs("tr", { children: [_jsx("th", { children: "Name" }), _jsx("th", { children: "Phone" }), _jsx("th", { children: "CDL" }), _jsx("th", { children: "CDL expires" }), _jsx("th", { children: "Medical card expires" }), _jsx("th", { children: "Hired" }), _jsx("th", { children: "Status" })] }) }), _jsxs("tbody", { children: [drivers === null && (_jsx("tr", { children: _jsx("td", { colSpan: 7, className: "muted", children: "Loading\u2026" }) })), drivers && shown.length === 0 && (_jsx("tr", { children: _jsx("td", { colSpan: 7, className: "empty-row", children: drivers.length === 0 ? "No drivers yet. Click “Add driver” to add the first one." : "No matches." }) })), shown.map((d) => (_jsxs("tr", { className: "clickable", onClick: () => setEditing(d), children: [_jsx("td", { children: _jsxs("strong", { children: [d.first_name, " ", d.last_name] }) }), _jsx("td", { children: d.phone || _jsx("span", { className: "muted", children: "\u2014" }) }), _jsx("td", { children: d.cdl_number ? `${d.cdl_number}${d.cdl_state ? ` (${d.cdl_state})` : ""}` : _jsx("span", { className: "muted", children: "\u2014" }) }), _jsx("td", { children: _jsx(Expiry, { date: d.cdl_expiry }) }), _jsx("td", { children: _jsx(Expiry, { date: d.medical_card_expiry }) }), _jsx("td", { children: formatDate(d.hire_date) }), _jsx("td", { children: _jsx("span", { className: `tag tag-${d.status}`, children: d.status }) })] }, d.id)))] })] }) }), editing && (_jsx(DriverForm, { driver: editing === "new" ? null : editing, onClose: () => setEditing(null), onSaved: () => {
                    setEditing(null);
                    load();
                } }))] }));
}
// The state list rarely changes: load it once per page visit and share it.
let statesRequest = null;
const loadStates = () => (statesRequest ??= api("/drivers/cdl-states").catch((e) => {
    statesRequest = null;
    throw e;
}));
const LAST_STATE_KEY = "fleetshield_cdl_state";
const SOURCE_LABEL = {
    barcode: "the license barcode",
    ocr: "the front of the license",
    ai: "the license photo (AI)",
};
function DriverForm({ driver, onClose, onSaved }) {
    const [error, setError] = useState("");
    const [busy, setBusy] = useState(false);
    const formRef = useRef(null);
    // CDL drag & drop
    const [scanning, setScanning] = useState(false);
    const [scanNote, setScanNote] = useState(null);
    const [cdlFile, setCdlFile] = useState(null);
    const [keepCdl, setKeepCdl] = useState(true);
    const [states, setStates] = useState([]);
    // Most fleets hire in one state, so remember the last choice.
    const [scanState, setScanState] = useState(driver?.cdl_state ?? localStorage.getItem(LAST_STATE_KEY) ?? "");
    useEffect(() => {
        loadStates()
            .then(setStates)
            .catch(() => setScanNote({ ok: false, text: "Couldn't load the list of states." }));
    }, []);
    const chooseState = (code) => {
        setScanState(code);
        setScanNote(null);
        if (code)
            localStorage.setItem(LAST_STATE_KEY, code);
    };
    const scanCdl = async (files) => {
        const { ok, errors } = checkFiles(files);
        if (!ok.length) {
            setScanNote({ ok: false, text: errors.join(" ") });
            return;
        }
        const file = ok[0];
        setScanning(true);
        setScanNote(null);
        const form = new FormData();
        form.append("file", file);
        form.append("state", scanState);
        try {
            const scan = await api("/drivers/scan-cdl", { method: "POST", form });
            const filled = fillInputs(formRef.current, {
                first_name: scan.first_name,
                last_name: scan.last_name,
                cdl_number: scan.cdl_number,
                cdl_state: scan.cdl_state ?? scanState,
                cdl_expiry: scan.cdl_expiry,
                address_street: scan.address_street,
                address_city: scan.address_city,
                address_state: scan.address_state,
                address_zip: scan.address_zip,
            });
            setCdlFile(file);
            setScanNote({
                ok: true,
                text: `Filled ${filled} field${filled === 1 ? "" : "s"} from ${SOURCE_LABEL[scan.source]}. Please check them before saving.`,
                warnings: scan.warnings,
            });
        }
        catch (err) {
            setScanNote({ ok: false, text: err.message });
        }
        finally {
            setScanning(false);
        }
    };
    const submit = async (e) => {
        e.preventDefault();
        const body = formValues(e.currentTarget);
        body.cdl_state = body.cdl_state.toUpperCase();
        body.address_state = body.address_state.toUpperCase();
        setBusy(true);
        setError("");
        let saved;
        try {
            saved = driver
                ? await api(`/drivers/${driver.id}`, { method: "PUT", body })
                : await api("/drivers", { method: "POST", body });
        }
        catch (err) {
            setError(err.message);
            setBusy(false);
            return;
        }
        // Also store the dropped CDL in the driver's documents.
        if (cdlFile && keepCdl) {
            const form = new FormData();
            form.append("file", cdlFile);
            form.append("doc_type", "cdl");
            form.append("title", `CDL – ${saved.first_name} ${saved.last_name}`);
            form.append("expiry_date", saved.cdl_expiry ?? "");
            form.append("driver_id", String(saved.id));
            try {
                await api("/documents", { method: "POST", form });
            }
            catch (err) {
                alert(`The driver was saved, but the CDL file could not be stored: ${err.message}`);
            }
        }
        onSaved();
    };
    const remove = async () => {
        if (!driver || !confirm(`Remove ${driver.first_name} ${driver.last_name}? Their documents will be kept.`))
            return;
        setBusy(true);
        try {
            await api(`/drivers/${driver.id}`, { method: "DELETE" });
            onSaved();
        }
        catch (err) {
            setError(err.message);
            setBusy(false);
        }
    };
    const v = (k) => driver?.[k] ?? "";
    return (_jsx(Modal, { title: driver ? "Edit driver" : "Add driver", onClose: onClose, children: _jsxs("form", { className: "form", onSubmit: submit, ref: formRef, children: [_jsxs("div", { className: "cdl-scan", children: [_jsxs("div", { className: "cdl-scan-head", children: [_jsx("span", { className: "cdl-scan-step", children: "Fill from a CDL" }), _jsxs("label", { className: "cdl-state", children: ["License state", _jsxs("select", { value: scanState, onChange: (e) => chooseState(e.target.value), disabled: scanning, children: [_jsx("option", { value: "", children: "Choose state\u2026" }), states.map((s) => (_jsx("option", { value: s.code, children: s.name }, s.code)))] })] })] }), scanState ? (_jsx(DropZone, { compact: true, busy: scanning, onFiles: scanCdl, icon: _jsx(UserIcon, { size: 26 }), title: scanning ? "Reading the license… this can take a few seconds" : "Drop the CDL here (front or back)", hint: "A sharp photo or scan, straight on, no glare. The back (barcode) is the most accurate." })) : (_jsx("p", { className: "cdl-scan-hint", children: "Choose the state on the license, then drop a photo of it to fill the form." }))] }), scanNote && (_jsxs("div", { className: `scan-note ${scanNote.ok ? "scan-ok" : "scan-error"}`, role: "status", children: [_jsx("p", { children: scanNote.text }), scanNote.warnings?.map((w) => (_jsx("p", { className: "scan-warning", children: w }, w))), scanNote.ok && cdlFile && (_jsxs("label", { className: "check", children: [_jsx("input", { type: "checkbox", checked: keepCdl, onChange: (e) => setKeepCdl(e.target.checked) }), "Save this CDL file to the driver's documents"] }))] })), _jsxs("div", { className: "form-row", children: [_jsxs("label", { children: ["First name", _jsx("input", { name: "first_name", defaultValue: v("first_name"), required: true, autoFocus: true })] }), _jsxs("label", { children: ["Last name", _jsx("input", { name: "last_name", defaultValue: v("last_name"), required: true })] })] }), _jsxs("div", { className: "form-row", children: [_jsxs("label", { children: ["Phone", _jsx("input", { name: "phone", type: "tel", defaultValue: v("phone") })] }), _jsxs("label", { children: ["Email", _jsx("input", { name: "email", type: "email", defaultValue: v("email") })] })] }), _jsxs("fieldset", { className: "form-group", children: [_jsx("legend", { children: "Address" }), _jsxs("label", { children: ["Street", _jsx("input", { name: "address_street", autoComplete: "off", defaultValue: v("address_street") })] }), _jsxs("div", { className: "form-row address-row", children: [_jsxs("label", { children: ["City", _jsx("input", { name: "address_city", autoComplete: "off", defaultValue: v("address_city") })] }), _jsxs("label", { className: "narrow", children: ["State", _jsx("input", { name: "address_state", maxLength: 2, placeholder: "TX", defaultValue: v("address_state") })] }), _jsxs("label", { className: "zip", children: ["ZIP", _jsx("input", { name: "address_zip", maxLength: 10, inputMode: "numeric", defaultValue: v("address_zip") })] })] })] }), _jsxs("div", { className: "form-row", children: [_jsxs("label", { children: ["CDL number", _jsx("input", { name: "cdl_number", defaultValue: v("cdl_number") })] }), _jsxs("label", { className: "narrow", children: ["State", _jsx("input", { name: "cdl_state", maxLength: 2, placeholder: "TX", defaultValue: v("cdl_state") })] })] }), _jsxs("div", { className: "form-row", children: [_jsxs("label", { children: ["CDL expires", _jsx("input", { name: "cdl_expiry", type: "date", defaultValue: v("cdl_expiry") })] }), _jsxs("label", { children: ["Medical card expires", _jsx("input", { name: "medical_card_expiry", type: "date", defaultValue: v("medical_card_expiry") })] })] }), _jsxs("div", { className: "form-row", children: [_jsxs("label", { children: ["Hire date", _jsx("input", { name: "hire_date", type: "date", defaultValue: v("hire_date") })] }), _jsxs("label", { children: ["Status", _jsxs("select", { name: "status", defaultValue: driver?.status ?? "active", children: [_jsx("option", { value: "active", children: "Active" }), _jsx("option", { value: "inactive", children: "Inactive" })] })] })] }), error && _jsx("div", { className: "form-error", children: error }), _jsxs("div", { className: "form-actions", children: [driver && (_jsx("button", { type: "button", className: "btn btn-danger-ghost", onClick: remove, disabled: busy, children: "Remove" })), _jsx("span", { className: "spacer" }), _jsx("button", { type: "button", className: "btn btn-ghost", onClick: onClose, children: "Cancel" }), _jsx("button", { className: "btn btn-primary", disabled: busy, children: busy ? "Saving…" : "Save" })] })] }) }));
}
export function Legend() {
    return (_jsxs("div", { className: "legend", children: [_jsx("span", { className: "expiry expiry-ok", children: "OK" }), _jsx("span", { className: "expiry expiry-soon", children: "Due in 30 days" }), _jsx("span", { className: "expiry expiry-expired", children: "Expired" })] }));
}
