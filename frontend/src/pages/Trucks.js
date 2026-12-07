import { jsx as _jsx, jsxs as _jsxs, Fragment as _Fragment } from "react/jsx-runtime";
import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import { PageHeader } from "../components/AppLayout";
import DropZone, { checkFiles } from "../components/DropZone";
import Expiry from "../components/Expiry";
import Modal from "../components/Modal";
import { SearchIcon, TruckIcon } from "../components/Icons";
import { fillInputs, formValues } from "../utils";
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
const SOURCE_LABEL = {
    barcode: "the VIN barcode and the printed text",
    ocr: "the registration",
    ai: "the registration (AI)",
};
function TruckForm({ truck, onClose, onSaved }) {
    const [error, setError] = useState("");
    const [busy, setBusy] = useState(false);
    const formRef = useRef(null);
    // Registration / cab card drag & drop
    const [scanning, setScanning] = useState(false);
    const [scanNote, setScanNote] = useState(null);
    const [regFile, setRegFile] = useState(null);
    const [keepReg, setKeepReg] = useState(true);
    const [vinCheck, setVinCheck] = useState(null);
    const scanRegistration = async (files) => {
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
        try {
            const scan = await api("/trucks/scan-registration", { method: "POST", form });
            const filled = fillInputs(formRef.current, {
                unit_number: scan.unit_number,
                vin: scan.vin,
                year: scan.year,
                make: scan.make,
                model: scan.model,
                plate_number: scan.plate_number,
                plate_state: scan.plate_state,
                registration_expiry: scan.registration_expiry,
            });
            setRegFile(file);
            setVinCheck(scan.vin ? scan.vin_valid : null);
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
        body.plate_state = body.plate_state.toUpperCase();
        body.vin = body.vin.toUpperCase();
        setBusy(true);
        setError("");
        let saved;
        try {
            saved = truck
                ? await api(`/trucks/${truck.id}`, { method: "PUT", body })
                : await api("/trucks", { method: "POST", body });
        }
        catch (err) {
            setError(err.message);
            setBusy(false);
            return;
        }
        // Also store the dropped registration in the truck's documents.
        if (regFile && keepReg) {
            const form = new FormData();
            form.append("file", regFile);
            form.append("doc_type", "registration");
            form.append("title", `Registration – Truck #${saved.unit_number}`);
            form.append("expiry_date", saved.registration_expiry ?? "");
            form.append("truck_id", String(saved.id));
            try {
                await api("/documents", { method: "POST", form });
            }
            catch (err) {
                alert(`The truck was saved, but the registration file could not be stored: ${err.message}`);
            }
        }
        onSaved();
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
    return (_jsx(Modal, { title: truck ? `Edit truck #${truck.unit_number}` : "Add truck", onClose: onClose, children: _jsxs("form", { className: "form", onSubmit: submit, ref: formRef, children: [_jsxs("div", { className: "cdl-scan", children: [_jsx("div", { className: "cdl-scan-head", children: _jsx("span", { className: "cdl-scan-step", children: "Fill from a registration or cab card" }) }), _jsx(DropZone, { compact: true, busy: scanning, onFiles: scanRegistration, icon: _jsx(TruckIcon, { size: 26 }), title: scanning ? "Reading the registration… this can take a few seconds" : "Drop the registration or cab card here", hint: "The PDF from the state works best. Photos: sharp, straight on, no glare." })] }), scanNote && (_jsxs("div", { className: `scan-note ${scanNote.ok ? "scan-ok" : "scan-error"}`, role: "status", children: [_jsx("p", { children: scanNote.text }), scanNote.warnings?.map((w) => (_jsx("p", { className: "scan-warning", children: w }, w))), scanNote.ok && regFile && (_jsxs("label", { className: "check", children: [_jsx("input", { type: "checkbox", checked: keepReg, onChange: (e) => setKeepReg(e.target.checked) }), "Save this file to the truck's documents"] }))] })), _jsxs("div", { className: "form-row", children: [_jsxs("label", { children: ["Unit number", _jsx("input", { name: "unit_number", defaultValue: v("unit_number"), required: true, autoFocus: true })] }), _jsxs("label", { children: [_jsxs("span", { children: ["VIN", " ", vinCheck !== null && (_jsx("span", { className: `vin-note ${vinCheck ? "ok" : "bad"}`, children: vinCheck ? "· check digit OK" : "· check this VIN" }))] }), _jsx("input", { name: "vin", maxLength: 17, defaultValue: v("vin"), onInput: () => setVinCheck(null) })] })] }), _jsxs("div", { className: "form-row three", children: [_jsxs("label", { children: ["Year", _jsx("input", { name: "year", type: "number", min: 1950, max: 2100, defaultValue: v("year") })] }), _jsxs("label", { children: ["Make", _jsx("input", { name: "make", placeholder: "Freightliner", defaultValue: v("make") })] }), _jsxs("label", { children: ["Model", _jsx("input", { name: "model", placeholder: "Cascadia", defaultValue: v("model") })] })] }), _jsxs("div", { className: "form-row", children: [_jsxs("label", { children: ["Plate number", _jsx("input", { name: "plate_number", defaultValue: v("plate_number") })] }), _jsxs("label", { className: "narrow", children: ["State", _jsx("input", { name: "plate_state", maxLength: 2, placeholder: "TX", defaultValue: v("plate_state") })] })] }), _jsxs("div", { className: "form-row three", children: [_jsxs("label", { children: ["Registration expires", _jsx("input", { name: "registration_expiry", type: "date", defaultValue: v("registration_expiry") })] }), _jsxs("label", { children: ["Annual inspection due", _jsx("input", { name: "annual_inspection_due", type: "date", defaultValue: v("annual_inspection_due") })] }), _jsxs("label", { children: ["Insurance expires", _jsx("input", { name: "insurance_expiry", type: "date", defaultValue: v("insurance_expiry") })] })] }), _jsxs("label", { children: ["Status", _jsxs("select", { name: "status", defaultValue: truck?.status ?? "active", children: [_jsx("option", { value: "active", children: "Active" }), _jsx("option", { value: "inactive", children: "Inactive" })] })] }), error && _jsx("div", { className: "form-error", children: error }), _jsxs("div", { className: "form-actions", children: [truck && (_jsx("button", { type: "button", className: "btn btn-danger-ghost", onClick: remove, disabled: busy, children: "Remove" })), _jsx("span", { className: "spacer" }), _jsx("button", { type: "button", className: "btn btn-ghost", onClick: onClose, children: "Cancel" }), _jsx("button", { className: "btn btn-primary", disabled: busy, children: busy ? "Saving…" : "Save" })] })] }) }));
}
