import { useEffect, useRef, useState, type FormEvent } from "react";
import { api } from "../api";
import { useCan } from "../auth";
import { PageHeader } from "../components/AppLayout";
import DropZone, { checkFiles } from "../components/DropZone";
import Expiry from "../components/Expiry";
import Modal from "../components/Modal";
import { SearchIcon, TruckIcon } from "../components/Icons";
import type { RegistrationScan, Truck } from "../types";
import { fillInputs, formValues } from "../utils";
import { Legend } from "./Drivers";

export default function Trucks() {
  const can = useCan();
  const [trucks, setTrucks] = useState<Truck[] | null>(null);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");
  const [editing, setEditing] = useState<Truck | "new" | null>(null);

  const load = () =>
    api<Truck[]>("/trucks")
      .then(setTrucks)
      .catch((e) => setError(e.message));

  useEffect(() => {
    load();
  }, []);

  const q = query.toLowerCase();
  const shown = (trucks ?? []).filter((t) =>
    `${t.unit_number} ${t.vin ?? ""} ${t.make ?? ""} ${t.plate_number ?? ""}`.toLowerCase().includes(q),
  );

  return (
    <>
      <PageHeader
        title="Trucks"
        subtitle="Registration, annual inspection and insurance for every unit."
        action={
          can.edit && (
            <button className="btn btn-primary" onClick={() => setEditing("new")}>
              Add truck
            </button>
          )
        }
      />
      {error && <div className="form-error">{error}</div>}

      <div className="toolbar">
        <label className="search">
          <SearchIcon size={18} />
          <input placeholder="Search by unit, VIN, make or plate" value={query} onChange={(e) => setQuery(e.target.value)} />
        </label>
        <Legend />
      </div>

      <div className="table-wrap">
        <table className="table">
          <thead>
            <tr>
              <th>Unit</th>
              <th>Truck</th>
              <th>Plate</th>
              <th>Registration</th>
              <th>Annual inspection</th>
              <th>Insurance</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {trucks === null && (
              <tr>
                <td colSpan={7} className="muted">
                  Loading…
                </td>
              </tr>
            )}
            {trucks && shown.length === 0 && (
              <tr>
                <td colSpan={7} className="empty-row">
                  {trucks.length === 0 ? "No trucks yet. Click “Add truck” to add the first one." : "No matches."}
                </td>
              </tr>
            )}
            {shown.map((t) => (
              <tr key={t.id} className="clickable" onClick={() => setEditing(t)}>
                <td>
                  <strong>#{t.unit_number}</strong>
                </td>
                <td>{[t.year, t.make, t.model].filter(Boolean).join(" ") || <span className="muted">—</span>}</td>
                <td>
                  {t.plate_number ? `${t.plate_number}${t.plate_state ? ` (${t.plate_state})` : ""}` : <span className="muted">—</span>}
                </td>
                <td>
                  <Expiry date={t.registration_expiry} />
                </td>
                <td>
                  <Expiry date={t.annual_inspection_due} />
                </td>
                <td>
                  <Expiry date={t.insurance_expiry} />
                </td>
                <td>
                  <span className={`tag tag-${t.status}`}>{t.status}</span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {editing && (
        <TruckForm
          truck={editing === "new" ? null : editing}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null);
            load();
          }}
        />
      )}
    </>
  );
}

const SOURCE_LABEL: Record<RegistrationScan["source"], string> = {
  barcode: "the VIN barcode and the printed text",
  ocr: "the registration",
  ai: "the registration (AI)",
};

function TruckForm({ truck, onClose, onSaved }: { truck: Truck | null; onClose: () => void; onSaved: () => void }) {
  const readOnly = !useCan().edit; // viewers can look, not change
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const formRef = useRef<HTMLFormElement>(null);

  // Registration / cab card drag & drop
  const [scanning, setScanning] = useState(false);
  const [scanNote, setScanNote] = useState<{ ok: boolean; text: string; warnings?: string[] } | null>(null);
  const [regFile, setRegFile] = useState<File | null>(null);
  const [keepReg, setKeepReg] = useState(true);
  const [vinCheck, setVinCheck] = useState<boolean | null>(null);

  const scanRegistration = async (files: File[]) => {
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
      const scan = await api<RegistrationScan>("/trucks/scan-registration", { method: "POST", form });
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
    } catch (err) {
      setScanNote({ ok: false, text: (err as Error).message });
    } finally {
      setScanning(false);
    }
  };

  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const body = formValues(e.currentTarget);
    body.plate_state = body.plate_state.toUpperCase();
    body.vin = body.vin.toUpperCase();
    setBusy(true);
    setError("");
    let saved: Truck;
    try {
      saved = truck
        ? await api<Truck>(`/trucks/${truck.id}`, { method: "PUT", body })
        : await api<Truck>("/trucks", { method: "POST", body });
    } catch (err) {
      setError((err as Error).message);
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
      } catch (err) {
        alert(`The truck was saved, but the registration file could not be stored: ${(err as Error).message}`);
      }
    }
    onSaved();
  };

  const remove = async () => {
    if (!truck || !confirm(`Remove truck #${truck.unit_number}? Its documents will be kept.`)) return;
    setBusy(true);
    try {
      await api(`/trucks/${truck.id}`, { method: "DELETE" });
      onSaved();
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  };

  const v = (k: keyof Truck) => String(truck?.[k] ?? "");

  return (
    <Modal title={readOnly ? `Truck #${truck?.unit_number}` : truck ? `Edit truck #${truck.unit_number}` : "Add truck"} onClose={onClose}>
      <form className="form" onSubmit={submit} ref={formRef}>
        {!readOnly && (
          <div className="cdl-scan">
            <div className="cdl-scan-head">
              <span className="cdl-scan-step">Fill from a registration or cab card</span>
            </div>
            <DropZone
              compact
              busy={scanning}
              onFiles={scanRegistration}
              icon={<TruckIcon size={26} />}
              title={scanning ? "Reading the registration… this can take a few seconds" : "Drop the registration or cab card here"}
              hint="The PDF from the state works best. Photos: sharp, straight on, no glare."
            />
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
              {scanNote.ok && regFile && (
                <label className="check">
                  <input type="checkbox" checked={keepReg} onChange={(e) => setKeepReg(e.target.checked)} />
                  Save this file to the truck's documents
                </label>
              )}
            </div>
          )}
          <div className="form-row">
            <label>
              Unit number
              <input name="unit_number" defaultValue={v("unit_number")} required autoFocus />
            </label>
            <label>
              <span>
                VIN{" "}
                {vinCheck !== null && (
                  <span className={`vin-note ${vinCheck ? "ok" : "bad"}`}>
                    {vinCheck ? "· check digit OK" : "· check this VIN"}
                  </span>
                )}
              </span>
              <input name="vin" maxLength={17} defaultValue={v("vin")} onInput={() => setVinCheck(null)} />
            </label>
          </div>
          <div className="form-row three">
            <label>
              Year
              <input name="year" type="number" min={1950} max={2100} defaultValue={v("year")} />
            </label>
            <label>
              Make
              <input name="make" placeholder="Freightliner" defaultValue={v("make")} />
            </label>
            <label>
              Model
              <input name="model" placeholder="Cascadia" defaultValue={v("model")} />
            </label>
          </div>
          <div className="form-row">
            <label>
              Plate number
              <input name="plate_number" defaultValue={v("plate_number")} />
            </label>
            <label className="narrow">
              State
              <input name="plate_state" maxLength={2} placeholder="TX" defaultValue={v("plate_state")} />
            </label>
          </div>
          <div className="form-row three">
            <label>
              Registration expires
              <input name="registration_expiry" type="date" defaultValue={v("registration_expiry")} />
            </label>
            <label>
              Annual inspection due
              <input name="annual_inspection_due" type="date" defaultValue={v("annual_inspection_due")} />
            </label>
            <label>
              Insurance expires
              <input name="insurance_expiry" type="date" defaultValue={v("insurance_expiry")} />
            </label>
          </div>
          <label>
            Status
            <select name="status" defaultValue={truck?.status ?? "active"}>
              <option value="active">Active</option>
              <option value="inactive">Inactive</option>
            </select>
          </label>
        </fieldset>
        {error && <div className="form-error">{error}</div>}
        <div className="form-actions">
          {truck && !readOnly && (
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
