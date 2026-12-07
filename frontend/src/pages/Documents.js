import { jsx as _jsx, jsxs as _jsxs, Fragment as _Fragment } from "react/jsx-runtime";
import { useEffect, useMemo, useState } from "react";
import { api, openFile } from "../api";
import { PageHeader } from "../components/AppLayout";
import Expiry from "../components/Expiry";
import DropZone, { checkFiles, MAX_FILE_MB, usePageFileDrop } from "../components/DropZone";
import Modal from "../components/Modal";
import { CloseIcon, FileIcon, SearchIcon } from "../components/Icons";
import { DOC_TYPES } from "../types";
import { formatDate, formatSize } from "../utils";
export default function Documents() {
    const [docs, setDocs] = useState(null);
    const [drivers, setDrivers] = useState([]);
    const [trucks, setTrucks] = useState([]);
    const [error, setError] = useState("");
    const [query, setQuery] = useState("");
    const [typeFilter, setTypeFilter] = useState("");
    const [uploading, setUploading] = useState(false);
    const [dropped, setDropped] = useState([]);
    // Drop files anywhere on the page to open the upload window with them.
    const dragging = usePageFileDrop(!uploading, (files) => {
        setDropped(files);
        setUploading(true);
    });
    const openUpload = () => {
        setDropped([]);
        setUploading(true);
    };
    const load = () => api("/documents")
        .then(setDocs)
        .catch((e) => setError(e.message));
    useEffect(() => {
        load();
        api("/drivers").then(setDrivers).catch(() => { });
        api("/trucks").then(setTrucks).catch(() => { });
    }, []);
    const driverName = useMemo(() => new Map(drivers.map((d) => [d.id, `${d.first_name} ${d.last_name}`])), [drivers]);
    const truckName = useMemo(() => new Map(trucks.map((t) => [t.id, `#${t.unit_number}`])), [trucks]);
    const q = query.toLowerCase();
    const shown = (docs ?? []).filter((d) => (!typeFilter || d.doc_type === typeFilter) &&
        `${d.title} ${d.original_filename}`.toLowerCase().includes(q));
    const view = (d) => openFile(`/documents/${d.id}/file`).catch((e) => setError(e.message));
    const remove = async (d) => {
        if (!confirm(`Delete "${d.title}"? This can't be undone.`))
            return;
        try {
            await api(`/documents/${d.id}`, { method: "DELETE" });
            load();
        }
        catch (e) {
            setError(e.message);
        }
    };
    return (_jsxs(_Fragment, { children: [_jsx(PageHeader, { title: "Documents", subtitle: "One place for CDLs, medical cards, registrations, permits and more.", action: _jsx("button", { className: "btn btn-primary", onClick: openUpload, children: "Upload documents" }) }), error && _jsx("div", { className: "form-error", children: error }), dragging && (_jsx("div", { className: "drop-overlay", children: _jsxs("div", { children: [_jsx(FileIcon, { size: 48 }), _jsx("strong", { children: "Drop files to upload" }), _jsxs("small", { children: ["PDF, JPG or PNG, up to ", MAX_FILE_MB, " MB each"] })] }) })), docs && docs.length === 0 && (_jsx(DropZone, { multiple: true, onFiles: (files) => {
                    setDropped(files);
                    setUploading(true);
                }, title: "Drag & drop documents here", hint: "or click to choose files. You can also drop files anywhere on this page." })), _jsxs("div", { className: "toolbar", children: [_jsxs("label", { className: "search", children: [_jsx(SearchIcon, { size: 18 }), _jsx("input", { placeholder: "Search documents", value: query, onChange: (e) => setQuery(e.target.value) })] }), _jsxs("select", { className: "filter", value: typeFilter, onChange: (e) => setTypeFilter(e.target.value), children: [_jsx("option", { value: "", children: "All types" }), Object.entries(DOC_TYPES).map(([k, label]) => (_jsx("option", { value: k, children: label }, k)))] })] }), _jsx("div", { className: "table-wrap", children: _jsxs("table", { className: "table", children: [_jsx("thead", { children: _jsxs("tr", { children: [_jsx("th", { children: "Title" }), _jsx("th", { children: "Type" }), _jsx("th", { children: "Belongs to" }), _jsx("th", { children: "Expires" }), _jsx("th", { children: "Uploaded" }), _jsx("th", { className: "right", children: "Actions" })] }) }), _jsxs("tbody", { children: [docs === null && (_jsx("tr", { children: _jsx("td", { colSpan: 6, className: "muted", children: "Loading\u2026" }) })), docs && shown.length === 0 && (_jsx("tr", { children: _jsx("td", { colSpan: 6, className: "empty-row", children: docs.length === 0 ? "No documents yet." : "No matches." }) })), shown.map((d) => (_jsxs("tr", { children: [_jsxs("td", { children: [_jsx("strong", { children: d.title }), _jsxs("small", { className: "sub", children: [d.original_filename, " \u00B7 ", formatSize(d.size_bytes)] })] }), _jsx("td", { children: DOC_TYPES[d.doc_type] ?? d.doc_type }), _jsxs("td", { children: [d.driver_id && driverName.get(d.driver_id), d.driver_id && d.truck_id && ", ", d.truck_id && truckName.get(d.truck_id), !d.driver_id && !d.truck_id && _jsx("span", { className: "muted", children: "Company" })] }), _jsx("td", { children: _jsx(Expiry, { date: d.expiry_date }) }), _jsx("td", { children: formatDate(d.uploaded_at) }), _jsxs("td", { className: "right nowrap", children: [_jsx("button", { className: "btn btn-small btn-ghost", onClick: () => view(d), children: "View" }), " ", _jsx("button", { className: "btn btn-small btn-danger-ghost", onClick: () => remove(d), children: "Delete" })] })] }, d.id)))] })] }) }), uploading && (_jsx(UploadForm, { initialFiles: dropped, drivers: drivers, trucks: trucks, onClose: () => setUploading(false), onSaved: () => {
                    setUploading(false);
                    load();
                } }))] }));
}
const fileKey = (f) => `${f.name}-${f.size}-${f.lastModified}`;
/** Guess the document type from a file name, e.g. "john_medical_card.pdf" -> medical_card. */
function guessType(name) {
    const n = name.toLowerCase();
    if (/med(ical)?[\s_-]*(card|cert)|dot[\s_-]*physical/.test(n))
        return "medical_card";
    if (/\bcdl\b|license|licence/.test(n))
        return "cdl";
    if (/\bmvr\b|motor[\s_-]*vehicle[\s_-]*record/.test(n))
        return "mvr";
    if (/drug|alcohol|clearinghouse/.test(n))
        return "drug_test";
    if (/regist/.test(n))
        return "registration";
    if (/insur|\bcoi\b/.test(n))
        return "insurance";
    if (/inspect/.test(n))
        return "inspection";
    if (/permit|ifta|irp/.test(n))
        return "permit";
    if (/lease/.test(n))
        return "lease";
    if (/applic/.test(n))
        return "application";
    return "other";
}
function UploadForm(props) {
    const initial = useMemo(() => checkFiles(props.initialFiles), [props.initialFiles]);
    const [files, setFiles] = useState(initial.ok);
    const [error, setError] = useState(initial.errors.join(" "));
    const [busy, setBusy] = useState(false);
    const [progress, setProgress] = useState("");
    const addFiles = (incoming) => {
        const { ok, errors } = checkFiles(incoming);
        setError(errors.join(" "));
        setFiles((current) => {
            const seen = new Set(current.map(fileKey));
            return [...current, ...ok.filter((f) => !seen.has(fileKey(f)))];
        });
    };
    const removeFile = (f) => setFiles((current) => current.filter((x) => x !== f));
    const submit = async (e) => {
        e.preventDefault();
        if (files.length === 0) {
            setError("Choose or drop at least one file.");
            return;
        }
        const shared = new FormData(e.currentTarget);
        setBusy(true);
        setError("");
        // Upload one by one so a single bad file doesn't stop the rest.
        const failed = [];
        const messages = [];
        for (const [i, file] of files.entries()) {
            setProgress(files.length > 1 ? `Uploading ${i + 1} of ${files.length}…` : "Uploading…");
            const form = new FormData();
            form.append("file", file);
            const chosenType = String(shared.get("doc_type"));
            form.append("doc_type", chosenType === "auto" ? guessType(file.name) : chosenType);
            for (const key of ["expiry_date", "driver_id", "truck_id"])
                form.append(key, String(shared.get(key) ?? ""));
            form.append("title", files.length === 1 ? String(shared.get("title") ?? "") : "");
            try {
                await api("/documents", { method: "POST", form });
            }
            catch (err) {
                failed.push(file);
                messages.push(`${file.name}: ${err.message}`);
            }
        }
        setProgress("");
        setBusy(false);
        if (failed.length === 0) {
            props.onSaved();
        }
        else {
            // Keep only the files that failed so the user can fix and retry.
            setFiles(failed);
            setError(messages.join(" "));
        }
    };
    return (_jsx(Modal, { title: files.length > 1 ? `Upload ${files.length} documents` : "Upload document", onClose: props.onClose, children: _jsxs("form", { className: "form", onSubmit: submit, children: [_jsx(DropZone, { multiple: true, busy: busy, onFiles: addFiles, title: files.length ? "Add more files" : "Drag & drop files here", hint: `or click to choose. PDF, JPG or PNG, up to ${MAX_FILE_MB} MB each.` }), files.length > 0 && (_jsx("ul", { className: "file-list", children: files.map((f) => (_jsxs("li", { children: [_jsx(FileIcon, { size: 18 }), _jsx("span", { className: "file-name", children: f.name }), _jsx("small", { children: formatSize(f.size) }), _jsx("button", { type: "button", className: "icon-btn", onClick: () => removeFile(f), disabled: busy, "aria-label": `Remove ${f.name}`, children: _jsx(CloseIcon, { size: 16 }) })] }, fileKey(f)))) })), _jsxs("div", { className: "form-row", children: [_jsxs("label", { children: ["Type", _jsxs("select", { name: "doc_type", defaultValue: "auto", required: true, children: [_jsx("option", { value: "auto", children: "Detect from file name" }), Object.entries(DOC_TYPES).map(([k, label]) => (_jsx("option", { value: k, children: label }, k)))] })] }), _jsxs("label", { children: ["Expires ", _jsx("span", { className: "optional", children: "optional" }), _jsx("input", { name: "expiry_date", type: "date" })] })] }), files.length <= 1 && (_jsxs("label", { children: ["Title ", _jsx("span", { className: "optional", children: "leave empty to use the file name" }), _jsx("input", { name: "title", maxLength: 200 })] })), _jsxs("div", { className: "form-row", children: [_jsxs("label", { children: ["Driver ", _jsx("span", { className: "optional", children: "optional" }), _jsxs("select", { name: "driver_id", defaultValue: "", children: [_jsx("option", { value: "", children: "\u2014" }), props.drivers.map((d) => (_jsxs("option", { value: d.id, children: [d.first_name, " ", d.last_name] }, d.id)))] })] }), _jsxs("label", { children: ["Truck ", _jsx("span", { className: "optional", children: "optional" }), _jsxs("select", { name: "truck_id", defaultValue: "", children: [_jsx("option", { value: "", children: "\u2014" }), props.trucks.map((t) => (_jsxs("option", { value: t.id, children: ["#", t.unit_number] }, t.id)))] })] })] }), error && _jsx("div", { className: "form-error", children: error }), _jsxs("div", { className: "form-actions", children: [_jsx("span", { className: "spacer" }), _jsx("button", { type: "button", className: "btn btn-ghost", onClick: props.onClose, children: "Cancel" }), _jsx("button", { className: "btn btn-primary", disabled: busy || files.length === 0, children: busy ? progress : files.length > 1 ? `Upload ${files.length} files` : "Upload" })] })] }) }));
}
