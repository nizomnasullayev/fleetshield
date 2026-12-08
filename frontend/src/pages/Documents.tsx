import { useEffect, useMemo, useState, type FormEvent } from "react";
import { api, openFile } from "../api";
import { useCan } from "../auth";
import { PageHeader } from "../components/AppLayout";
import Expiry from "../components/Expiry";
import DropZone, { checkFiles, MAX_FILE_MB, usePageFileDrop } from "../components/DropZone";
import Modal from "../components/Modal";
import { CloseIcon, FileIcon, SearchIcon } from "../components/Icons";
import { DOC_TYPES, type DocumentItem, type Driver, type Truck } from "../types";
import { formatDate, formatSize } from "../utils";

export default function Documents() {
  const can = useCan();
  const [docs, setDocs] = useState<DocumentItem[] | null>(null);
  const [drivers, setDrivers] = useState<Driver[]>([]);
  const [trucks, setTrucks] = useState<Truck[]>([]);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");
  const [typeFilter, setTypeFilter] = useState("");
  const [uploading, setUploading] = useState(false);
  const [dropped, setDropped] = useState<File[]>([]);

  // Drop files anywhere on the page to open the upload window with them.
  const dragging = usePageFileDrop(can.edit && !uploading, (files) => {
    setDropped(files);
    setUploading(true);
  });

  const openUpload = () => {
    setDropped([]);
    setUploading(true);
  };

  const load = () =>
    api<DocumentItem[]>("/documents")
      .then(setDocs)
      .catch((e) => setError(e.message));

  useEffect(() => {
    load();
    api<Driver[]>("/drivers").then(setDrivers).catch(() => {});
    api<Truck[]>("/trucks").then(setTrucks).catch(() => {});
  }, []);

  const driverName = useMemo(() => new Map(drivers.map((d) => [d.id, `${d.first_name} ${d.last_name}`])), [drivers]);
  const truckName = useMemo(() => new Map(trucks.map((t) => [t.id, `#${t.unit_number}`])), [trucks]);

  const q = query.toLowerCase();
  const shown = (docs ?? []).filter(
    (d) =>
      (!typeFilter || d.doc_type === typeFilter) &&
      `${d.title} ${d.original_filename}`.toLowerCase().includes(q),
  );

  const view = (d: DocumentItem) => openFile(`/documents/${d.id}/file`).catch((e) => setError(e.message));

  const remove = async (d: DocumentItem) => {
    if (!confirm(`Delete "${d.title}"? This can't be undone.`)) return;
    try {
      await api(`/documents/${d.id}`, { method: "DELETE" });
      load();
    } catch (e) {
      setError((e as Error).message);
    }
  };

  return (
    <>
      <PageHeader
        title="Documents"
        subtitle="One place for CDLs, medical cards, registrations, permits and more."
        action={
          can.edit && (
            <button className="btn btn-primary" onClick={openUpload}>
              Upload documents
            </button>
          )
        }
      />
      {error && <div className="form-error">{error}</div>}

      {dragging && (
        <div className="drop-overlay">
          <div>
            <FileIcon size={48} />
            <strong>Drop files to upload</strong>
            <small>PDF, JPG or PNG, up to {MAX_FILE_MB} MB each</small>
          </div>
        </div>
      )}

      {docs && docs.length === 0 && can.edit && (
        <DropZone
          multiple
          onFiles={(files) => {
            setDropped(files);
            setUploading(true);
          }}
          title="Drag & drop documents here"
          hint="or click to choose files. You can also drop files anywhere on this page."
        />
      )}

      <div className="toolbar">
        <label className="search">
          <SearchIcon size={18} />
          <input placeholder="Search documents" value={query} onChange={(e) => setQuery(e.target.value)} />
        </label>
        <select className="filter" value={typeFilter} onChange={(e) => setTypeFilter(e.target.value)}>
          <option value="">All types</option>
          {Object.entries(DOC_TYPES).map(([k, label]) => (
            <option key={k} value={k}>
              {label}
            </option>
          ))}
        </select>
      </div>

      <div className="table-wrap">
        <table className="table">
          <thead>
            <tr>
              <th>Title</th>
              <th>Type</th>
              <th>Belongs to</th>
              <th>Expires</th>
              <th>Uploaded</th>
              <th className="right">Actions</th>
            </tr>
          </thead>
          <tbody>
            {docs === null && (
              <tr>
                <td colSpan={6} className="muted">
                  Loading…
                </td>
              </tr>
            )}
            {docs && shown.length === 0 && (
              <tr>
                <td colSpan={6} className="empty-row">
                  {docs.length === 0 ? "No documents yet." : "No matches."}
                </td>
              </tr>
            )}
            {shown.map((d) => (
              <tr key={d.id}>
                <td>
                  <strong>{d.title}</strong>
                  <small className="sub">
                    {d.original_filename} · {formatSize(d.size_bytes)}
                  </small>
                </td>
                <td>{DOC_TYPES[d.doc_type] ?? d.doc_type}</td>
                <td>
                  {d.driver_id && driverName.get(d.driver_id)}
                  {d.driver_id && d.truck_id && ", "}
                  {d.truck_id && truckName.get(d.truck_id)}
                  {!d.driver_id && !d.truck_id && <span className="muted">Company</span>}
                </td>
                <td>
                  <Expiry date={d.expiry_date} />
                </td>
                <td>{formatDate(d.uploaded_at)}</td>
                <td className="right nowrap">
                  <button className="btn btn-small btn-ghost" onClick={() => view(d)}>
                    View
                  </button>
                  {can.edit && (
                    <>
                      {" "}
                      <button className="btn btn-small btn-danger-ghost" onClick={() => remove(d)}>
                        Delete
                      </button>
                    </>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {uploading && (
        <UploadForm
          initialFiles={dropped}
          drivers={drivers}
          trucks={trucks}
          onClose={() => setUploading(false)}
          onSaved={() => {
            setUploading(false);
            load();
          }}
        />
      )}
    </>
  );
}

const fileKey = (f: File) => `${f.name}-${f.size}-${f.lastModified}`;

/** Guess the document type from a file name, e.g. "john_medical_card.pdf" -> medical_card. */
function guessType(name: string): string {
  const n = name.toLowerCase();
  if (/med(ical)?[\s_-]*(card|cert)|dot[\s_-]*physical/.test(n)) return "medical_card";
  if (/\bcdl\b|license|licence/.test(n)) return "cdl";
  if (/\bmvr\b|motor[\s_-]*vehicle[\s_-]*record/.test(n)) return "mvr";
  if (/drug|alcohol|clearinghouse/.test(n)) return "drug_test";
  if (/regist/.test(n)) return "registration";
  if (/insur|\bcoi\b/.test(n)) return "insurance";
  if (/inspect/.test(n)) return "inspection";
  if (/permit|ifta|irp/.test(n)) return "permit";
  if (/lease/.test(n)) return "lease";
  if (/applic/.test(n)) return "application";
  return "other";
}

interface UploadProps {
  initialFiles: File[];
  drivers: Driver[];
  trucks: Truck[];
  onClose: () => void;
  onSaved: () => void;
}

function UploadForm(props: UploadProps) {
  const initial = useMemo(() => checkFiles(props.initialFiles), [props.initialFiles]);
  const [files, setFiles] = useState<File[]>(initial.ok);
  const [error, setError] = useState(initial.errors.join(" "));
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState("");

  const addFiles = (incoming: File[]) => {
    const { ok, errors } = checkFiles(incoming);
    setError(errors.join(" "));
    setFiles((current) => {
      const seen = new Set(current.map(fileKey));
      return [...current, ...ok.filter((f) => !seen.has(fileKey(f)))];
    });
  };

  const removeFile = (f: File) => setFiles((current) => current.filter((x) => x !== f));

  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (files.length === 0) {
      setError("Choose or drop at least one file.");
      return;
    }
    const shared = new FormData(e.currentTarget);
    setBusy(true);
    setError("");

    // Upload one by one so a single bad file doesn't stop the rest.
    const failed: File[] = [];
    const messages: string[] = [];
    for (const [i, file] of files.entries()) {
      setProgress(files.length > 1 ? `Uploading ${i + 1} of ${files.length}…` : "Uploading…");
      const form = new FormData();
      form.append("file", file);
      const chosenType = String(shared.get("doc_type"));
      form.append("doc_type", chosenType === "auto" ? guessType(file.name) : chosenType);
      for (const key of ["expiry_date", "driver_id", "truck_id"]) form.append(key, String(shared.get(key) ?? ""));
      form.append("title", files.length === 1 ? String(shared.get("title") ?? "") : "");
      try {
        await api("/documents", { method: "POST", form });
      } catch (err) {
        failed.push(file);
        messages.push(`${file.name}: ${(err as Error).message}`);
      }
    }

    setProgress("");
    setBusy(false);
    if (failed.length === 0) {
      props.onSaved();
    } else {
      // Keep only the files that failed so the user can fix and retry.
      setFiles(failed);
      setError(messages.join(" "));
    }
  };

  return (
    <Modal title={files.length > 1 ? `Upload ${files.length} documents` : "Upload document"} onClose={props.onClose}>
      <form className="form" onSubmit={submit}>
        <DropZone
          multiple
          busy={busy}
          onFiles={addFiles}
          title={files.length ? "Add more files" : "Drag & drop files here"}
          hint={`or click to choose. PDF, JPG or PNG, up to ${MAX_FILE_MB} MB each.`}
        />

        {files.length > 0 && (
          <ul className="file-list">
            {files.map((f) => (
              <li key={fileKey(f)}>
                <FileIcon size={18} />
                <span className="file-name">{f.name}</span>
                <small>{formatSize(f.size)}</small>
                <button
                  type="button"
                  className="icon-btn"
                  onClick={() => removeFile(f)}
                  disabled={busy}
                  aria-label={`Remove ${f.name}`}
                >
                  <CloseIcon size={16} />
                </button>
              </li>
            ))}
          </ul>
        )}

        <div className="form-row">
          <label>
            Type
            <select name="doc_type" defaultValue="auto" required>
              <option value="auto">Detect from file name</option>
              {Object.entries(DOC_TYPES).map(([k, label]) => (
                <option key={k} value={k}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <label>
            Expires <span className="optional">optional</span>
            <input name="expiry_date" type="date" />
          </label>
        </div>
        {files.length <= 1 && (
          <label>
            Title <span className="optional">leave empty to use the file name</span>
            <input name="title" maxLength={200} />
          </label>
        )}
        <div className="form-row">
          <label>
            Driver <span className="optional">optional</span>
            <select name="driver_id" defaultValue="">
              <option value="">—</option>
              {props.drivers.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.first_name} {d.last_name}
                </option>
              ))}
            </select>
          </label>
          <label>
            Truck <span className="optional">optional</span>
            <select name="truck_id" defaultValue="">
              <option value="">—</option>
              {props.trucks.map((t) => (
                <option key={t.id} value={t.id}>
                  #{t.unit_number}
                </option>
              ))}
            </select>
          </label>
        </div>
        {error && <div className="form-error">{error}</div>}
        <div className="form-actions">
          <span className="spacer" />
          <button type="button" className="btn btn-ghost" onClick={props.onClose}>
            Cancel
          </button>
          <button className="btn btn-primary" disabled={busy || files.length === 0}>
            {busy ? progress : files.length > 1 ? `Upload ${files.length} files` : "Upload"}
          </button>
        </div>
      </form>
    </Modal>
  );
}
