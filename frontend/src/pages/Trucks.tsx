import { useEffect, useState, type FormEvent } from "react";
import { api } from "../api";
import { PageHeader } from "../components/AppLayout";
import Expiry from "../components/Expiry";
import Modal from "../components/Modal";
import { SearchIcon } from "../components/Icons";
import type { Truck } from "../types";
import { formValues } from "../utils";
import { Legend } from "./Drivers";

export default function Trucks() {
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
          <button className="btn btn-primary" onClick={() => setEditing("new")}>
            Add truck
          </button>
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

function TruckForm({ truck, onClose, onSaved }: { truck: Truck | null; onClose: () => void; onSaved: () => void }) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const body = formValues(e.currentTarget);
    body.plate_state = body.plate_state.toUpperCase();
    body.vin = body.vin.toUpperCase();
    setBusy(true);
    setError("");
    try {
      if (truck) await api(`/trucks/${truck.id}`, { method: "PUT", body });
      else await api("/trucks", { method: "POST", body });
      onSaved();
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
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
    <Modal title={truck ? `Edit truck #${truck.unit_number}` : "Add truck"} onClose={onClose}>
      <form className="form" onSubmit={submit}>
        <div className="form-row">
          <label>
            Unit number
            <input name="unit_number" defaultValue={v("unit_number")} required autoFocus />
          </label>
          <label>
            VIN
            <input name="vin" maxLength={17} defaultValue={v("vin")} />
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
        {error && <div className="form-error">{error}</div>}
        <div className="form-actions">
          {truck && (
            <button type="button" className="btn btn-danger-ghost" onClick={remove} disabled={busy}>
              Remove
            </button>
          )}
          <span className="spacer" />
          <button type="button" className="btn btn-ghost" onClick={onClose}>
            Cancel
          </button>
          <button className="btn btn-primary" disabled={busy}>
            {busy ? "Saving…" : "Save"}
          </button>
        </div>
      </form>
    </Modal>
  );
}
