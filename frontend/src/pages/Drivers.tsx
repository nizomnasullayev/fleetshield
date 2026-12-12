import { useEffect, useRef, useState, type FormEvent } from "react";
import { api } from "../api";
import { useCan } from "../auth";
import { PageHeader } from "../components/AppLayout";
import DropZone, { checkFiles } from "../components/DropZone";
import Expiry from "../components/Expiry";
import ImportDialog from "../components/ImportDialog";
import Modal from "../components/Modal";
import { SearchIcon, UserIcon } from "../components/Icons";
import { CHECKLIST, checklistGaps, DRIVER_STATUS_LABEL, statusLabel } from "../fleet";
import type { CdlScan, Driver, DriverStatus, Truck } from "../types";
import { aYearAfter, fillInputs, formatDate, formValues } from "../utils";

type Tab = DriverStatus | "all";

export default function Drivers() {
  const can = useCan();
  const [drivers, setDrivers] = useState<Driver[] | null>(null);
  const [trucks, setTrucks] = useState<Truck[]>([]);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");
  const [tab, setTab] = useState<Tab>("active");
  const [editing, setEditing] = useState<Driver | "new" | null>(null);
  const [importing, setImporting] = useState(false);

  const load = () => {
    api<Driver[]>("/drivers")
      .then(setDrivers)
      .catch((e) => setError(e.message));
    api<Truck[]>("/trucks")
      .then(setTrucks)
      .catch((e) => setError(e.message));
  };

  useEffect(() => {
    load();
  }, []);

  const unit = new Map(trucks.map((t) => [t.id, t.unit_number]));
  const count = (status: DriverStatus) => (drivers ?? []).filter((d) => d.status === status).length;
  const tabs: { key: Tab; label: string; n: number }[] = [
    { key: "active", label: "Active", n: count("active") },
    { key: "terminated", label: "Terminated", n: count("terminated") },
    { key: "inactive", label: "Inactive", n: count("inactive") },
    { key: "all", label: "All", n: drivers?.length ?? 0 },
  ];

  const q = query.toLowerCase();
  const shown = (drivers ?? []).filter(
    (d) =>
      (tab === "all" || d.status === tab) &&
      `${d.first_name} ${d.last_name} ${d.cdl_number ?? ""} ${d.phone ?? ""} ${d.truck_id ? unit.get(d.truck_id) : ""}`
        .toLowerCase()
        .includes(q),
  );

  return (
    <>
      <PageHeader
        title="Drivers"
        subtitle="CDL and medical card dates, the hiring checklist, and who drives which truck."
        action={
          can.edit && (
            <div className="head-actions">
              <button className="btn btn-ghost" onClick={() => setImporting(true)}>
                Import from Excel
              </button>
              <button className="btn btn-primary" onClick={() => setEditing("new")}>
                Add driver
              </button>
            </div>
          )
        }
      />
      {error && <div className="form-error">{error}</div>}

      <div className="toolbar">
        <label className="search">
          <SearchIcon size={18} />
          <input placeholder="Search by name, CDL, phone or unit" value={query} onChange={(e) => setQuery(e.target.value)} />
        </label>
        <div className="tabs" role="tablist">
          {tabs
            .filter((t) => t.n > 0 || t.key === "active" || t.key === tab)
            .map((t) => (
              <button
                key={t.key}
                role="tab"
                aria-selected={tab === t.key}
                className={`tab ${tab === t.key ? "on" : ""}`}
                onClick={() => setTab(t.key)}
              >
                {t.label} <span className="tab-count">{t.n}</span>
              </button>
            ))}
        </div>
        <Legend />
      </div>

      <div className="table-wrap">
        <table className="table">
          <thead>
            <tr>
              <th>Name</th>
              <th>Truck</th>
              <th>Phone</th>
              <th>CDL</th>
              <th>CDL expires</th>
              <th>Medical card expires</th>
              <th>{tab === "terminated" ? "Terminated" : "Hiring checklist"}</th>
            </tr>
          </thead>
          <tbody>
            {drivers === null && (
              <tr>
                <td colSpan={7} className="muted">
                  Loading…
                </td>
              </tr>
            )}
            {drivers && shown.length === 0 && (
              <tr>
                <td colSpan={7} className="empty-row">
                  {drivers.length === 0
                    ? "No drivers yet. Click “Add driver”, or “Import from Excel” to bring in your current list."
                    : "No matches."}
                </td>
              </tr>
            )}
            {shown.map((d) => (
              <tr key={d.id} className="clickable" onClick={() => setEditing(d)}>
                <td>
                  <strong>
                    {d.first_name} {d.last_name}
                  </strong>
                  {tab === "all" && d.status !== "active" && (
                    <span className={`tag tag-${d.status} name-tag`}>{DRIVER_STATUS_LABEL[d.status]}</span>
                  )}
                </td>
                <td>{d.truck_id && unit.has(d.truck_id) ? `#${unit.get(d.truck_id)}` : <span className="muted">—</span>}</td>
                <td className="nowrap">{d.phone || <span className="muted">—</span>}</td>
                <td>
                  {d.cdl_number ? `${d.cdl_number}${d.cdl_state ? ` (${d.cdl_state})` : ""}` : <span className="muted">—</span>}
                </td>
                <td>
                  <Expiry date={d.cdl_expiry} />
                </td>
                <td>
                  <Expiry date={d.medical_card_expiry} />
                </td>
                <td>{d.status === "terminated" ? formatDate(d.termination_date) : <ChecklistCell driver={d} />}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {editing && (
        <DriverForm
          driver={editing === "new" ? null : editing}
          trucks={trucks}
          drivers={drivers ?? []}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null);
            load();
          }}
        />
      )}
      {importing && (
        <ImportDialog
          onClose={() => setImporting(false)}
          onDone={() => {
            setImporting(false);
            load();
          }}
        />
      )}
    </>
  );
}

/** "Complete", or what's waiting for the driver and what hasn't been started. */
function ChecklistCell({ driver }: { driver: Driver }) {
  const { waiting, missing } = checklistGaps(driver);
  if (!waiting.length && !missing.length) return <span className="check-state check-done">Complete</span>;
  return (
    <div className="check-cell">
      {waiting.length > 0 && <span className="check-state check-waiting">Waiting: {waiting.join(", ")}</span>}
      {missing.length > 0 && (
        <span className="check-state check-missing">
          {missing.length === CHECKLIST.length ? "Not started" : `Not started: ${missing.join(", ")}`}
        </span>
      )}
    </div>
  );
}

interface StateOption {
  code: string;
  name: string;
}

// The state list rarely changes: load it once per page visit and share it.
let statesRequest: Promise<StateOption[]> | null = null;
const loadStates = () => (statesRequest ??= api<StateOption[]>("/drivers/cdl-states").catch((e) => {
  statesRequest = null;
  throw e;
}));

const LAST_STATE_KEY = "fleetshield_cdl_state";

const SOURCE_LABEL: Record<CdlScan["source"], string> = {
  barcode: "the license barcode",
  ocr: "the front of the license",
  ai: "the license photo (AI)",
};

interface FormProps {
  driver: Driver | null;
  trucks: Truck[];
  drivers: Driver[];
  onClose: () => void;
  onSaved: () => void;
}

function DriverForm({ driver, trucks, drivers, onClose, onSaved }: FormProps) {
  const readOnly = !useCan().edit; // viewers can look, not change
  const [status, setStatus] = useState<DriverStatus>(driver?.status ?? "active");
  const [checkDates, setCheckDates] = useState({
    clearinghouse_date: driver?.clearinghouse_date ?? "",
    mvr_date: driver?.mvr_date ?? "",
  });

  // Who drives each truck now, to show next to it in the list.
  const drivenBy = new Map<number, string>();
  for (const d of drivers) {
    if (d.truck_id && d.id !== driver?.id && d.status !== "terminated") {
      drivenBy.set(d.truck_id, `${d.first_name} ${d.last_name}`);
    }
  }
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const formRef = useRef<HTMLFormElement>(null);

  // CDL drag & drop
  const [scanning, setScanning] = useState(false);
  const [scanNote, setScanNote] = useState<{ ok: boolean; text: string; warnings?: string[] } | null>(null);
  const [cdlFile, setCdlFile] = useState<File | null>(null);
  const [keepCdl, setKeepCdl] = useState(true);
  const [states, setStates] = useState<StateOption[]>([]);
  // Most fleets hire in one state, so remember the last choice.
  const [scanState, setScanState] = useState(driver?.cdl_state ?? localStorage.getItem(LAST_STATE_KEY) ?? "");

  useEffect(() => {
    loadStates()
      .then(setStates)
      .catch(() => setScanNote({ ok: false, text: "Couldn't load the list of states." }));
  }, []);

  const chooseState = (code: string) => {
    setScanState(code);
    setScanNote(null);
    if (code) localStorage.setItem(LAST_STATE_KEY, code);
  };

  const scanCdl = async (files: File[]) => {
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
      const scan = await api<CdlScan>("/drivers/scan-cdl", { method: "POST", form });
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
    } catch (err) {
      setScanNote({ ok: false, text: (err as Error).message });
    } finally {
      setScanning(false);
    }
  };

  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const body = formValues(e.currentTarget);
    body.cdl_state = body.cdl_state.toUpperCase();
    body.address_state = body.address_state.toUpperCase();
    setBusy(true);
    setError("");
    let saved: Driver;
    try {
      saved = driver
        ? await api<Driver>(`/drivers/${driver.id}`, { method: "PUT", body })
        : await api<Driver>("/drivers", { method: "POST", body });
    } catch (err) {
      setError((err as Error).message);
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
      } catch (err) {
        alert(`The driver was saved, but the CDL file could not be stored: ${(err as Error).message}`);
      }
    }
    onSaved();
  };

  const remove = async () => {
    if (!driver || !confirm(`Remove ${driver.first_name} ${driver.last_name}? Their documents will be kept.`)) return;
    setBusy(true);
    try {
      await api(`/drivers/${driver.id}`, { method: "DELETE" });
      onSaved();
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  };

  const swapNames = () => {
    const form = formRef.current;
    if (!form) return;
    const first = form.elements.namedItem("first_name") as HTMLInputElement;
    const last = form.elements.namedItem("last_name") as HTMLInputElement;
    [first.value, last.value] = [last.value, first.value];
  };

  const v = (k: keyof Driver) => (driver?.[k] as string | null) ?? "";

  return (
    <Modal title={readOnly ? "Driver" : driver ? "Edit driver" : "Add driver"} onClose={onClose}>
      <form className="form" onSubmit={submit} ref={formRef}>
        {!readOnly && (
          <div className="cdl-scan">
            <div className="cdl-scan-head">
              <span className="cdl-scan-step">Fill from a CDL</span>
              <label className="cdl-state">
                License state
                <select value={scanState} onChange={(e) => chooseState(e.target.value)} disabled={scanning}>
                  <option value="">Choose state…</option>
                  {states.map((s) => (
                    <option key={s.code} value={s.code}>
                      {s.name}
                    </option>
                  ))}
                </select>
              </label>
            </div>
            {scanState ? (
              <DropZone
                compact
                busy={scanning}
                onFiles={scanCdl}
                icon={<UserIcon size={26} />}
                title={scanning ? "Reading the license… this can take a few seconds" : "Drop the CDL here (front or back)"}
                hint="A sharp photo or scan, straight on, no glare. The back (barcode) is the most accurate."
              />
            ) : (
              <p className="cdl-scan-hint">Choose the state on the license, then drop a photo of it to fill the form.</p>
            )}
          </div>
        )}
        <fieldset className="contents" disabled={readOnly}>
          {scanNote && (
            <div className={`scan-note ${scanNote.ok ? "scan-ok" : "scan-error"}`} role="status">
              <p>{scanNote.text}</p>
              {scanNote.warnings?.map((w) => (
                <p key={w} className="scan-warning">
                  {w}
                </p>
              ))}
              {scanNote.ok && cdlFile && (
                <label className="check">
                  <input type="checkbox" checked={keepCdl} onChange={(e) => setKeepCdl(e.target.checked)} />
                  Save this CDL file to the driver's documents
                </label>
              )}
            </div>
          )}
          <div className="form-row name-row">
            <label>
              First name
              <input name="first_name" defaultValue={v("first_name")} required autoFocus />
            </label>
            {!readOnly && (
              <button type="button" className="swap-btn" onClick={swapNames} title="Swap first and last name" aria-label="Swap first and last name">
                ⇄
              </button>
            )}
            <label>
              Last name
              <input name="last_name" defaultValue={v("last_name")} required />
            </label>
          </div>
          <div className="form-row">
            <label>
              Phone
              <input name="phone" type="tel" defaultValue={v("phone")} />
            </label>
            <label>
              Email
              <input name="email" type="email" defaultValue={v("email")} />
            </label>
          </div>
          <fieldset className="form-group">
            <legend>Address</legend>
            <label>
              Street
              <input name="address_street" autoComplete="off" defaultValue={v("address_street")} />
            </label>
            <div className="form-row address-row">
              <label>
                City
                <input name="address_city" autoComplete="off" defaultValue={v("address_city")} />
              </label>
              <label className="narrow">
                State
                <input name="address_state" maxLength={2} placeholder="TX" defaultValue={v("address_state")} />
              </label>
              <label className="zip">
                ZIP
                <input name="address_zip" maxLength={10} inputMode="numeric" defaultValue={v("address_zip")} />
              </label>
            </div>
          </fieldset>
          <div className="form-row">
            <label>
              Date of birth
              <input name="date_of_birth" type="date" defaultValue={v("date_of_birth")} />
            </label>
            <label>
              Hire date
              <input name="hire_date" type="date" defaultValue={v("hire_date")} />
            </label>
          </div>
          <div className="form-row">
            <label>
              CDL number
              <input name="cdl_number" defaultValue={v("cdl_number")} />
            </label>
            <label className="narrow">
              State
              <input name="cdl_state" maxLength={2} placeholder="TX" defaultValue={v("cdl_state")} />
            </label>
          </div>
          <div className="form-row">
            <label>
              CDL expires
              <input name="cdl_expiry" type="date" defaultValue={v("cdl_expiry")} />
            </label>
            <label>
              Medical card expires
              <input name="medical_card_expiry" type="date" defaultValue={v("medical_card_expiry")} />
            </label>
          </div>
          <div className="form-row">
            <label>
              Status
              <select name="status" value={status} onChange={(e) => setStatus(e.target.value as DriverStatus)}>
                <option value="active">Active</option>
                <option value="inactive">Inactive</option>
                <option value="terminated">Terminated</option>
              </select>
            </label>
            {status === "terminated" ? (
              <label>
                Termination date
                <input
                  name="termination_date"
                  type="date"
                  defaultValue={v("termination_date") || new Date().toLocaleDateString("en-CA")}
                />
              </label>
            ) : (
              <label>
                Truck
                <select name="truck_id" defaultValue={driver?.truck_id ?? ""}>
                  <option value="">No truck</option>
                  {trucks.map((t) => (
                    <option key={t.id} value={t.id}>
                      #{t.unit_number}
                      {t.make ? ` · ${t.make}` : ""}
                      {drivenBy.has(t.id) ? ` · ${drivenBy.get(t.id)}` : ""}
                      {t.status !== "active" ? " (inactive)" : ""}
                    </option>
                  ))}
                </select>
              </label>
            )}
          </div>
          <fieldset className="form-group">
            <legend>Hiring checklist</legend>
            {CHECKLIST.map((item) => {
              const dateKey =
                item.key === "clearinghouse_status" ? "clearinghouse_date" : item.key === "mvr_status" ? "mvr_date" : null;
              const next = dateKey && checkDates[dateKey] ? aYearAfter(checkDates[dateKey]) : null;
              return (
                <div className="checklist-row" key={item.key}>
                  <span className="checklist-label">{item.label}</span>
                  <select name={item.key} defaultValue={driver?.[item.key] ?? ""} aria-label={item.label}>
                    {([null, "waiting", "done", "na"] as const).map((s) => (
                      <option key={s ?? ""} value={s ?? ""}>
                        {statusLabel(s, item.done)}
                      </option>
                    ))}
                  </select>
                  {dateKey ? (
                    <label className="checklist-date">
                      <input
                        name={dateKey}
                        type="date"
                        value={checkDates[dateKey]}
                        onChange={(e) => setCheckDates((c) => ({ ...c, [dateKey]: e.target.value }))}
                        aria-label={`${item.label} date`}
                      />
                      <small>{next ? `Next due ${formatDate(next)}` : item.key === "mvr_status" ? "Date pulled" : "Date of query"}</small>
                    </label>
                  ) : (
                    <span />
                  )}
                </div>
              );
            })}
            <p className="hint">The Clearinghouse query and the MVR review are needed every year. We remind you before they're due.</p>
          </fieldset>
        </fieldset>
        {error && <div className="form-error">{error}</div>}
        <div className="form-actions">
          {driver && !readOnly && (
            <button type="button" className="btn btn-danger-ghost" onClick={remove} disabled={busy}>
              Remove
            </button>
          )}
          <span className="spacer" />
          <button type="button" className="btn btn-ghost" onClick={onClose}>
            {readOnly ? "Close" : "Cancel"}
          </button>
          {!readOnly && (
            <button className="btn btn-primary" disabled={busy}>
              {busy ? "Saving…" : "Save"}
            </button>
          )}
        </div>
      </form>
    </Modal>
  );
}

export function Legend() {
  return (
    <div className="legend">
      <span className="expiry expiry-ok">OK</span>
      <span className="expiry expiry-soon">Due in 30 days</span>
      <span className="expiry expiry-expired">Expired</span>
    </div>
  );
}
