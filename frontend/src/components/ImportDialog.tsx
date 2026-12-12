import { useState } from "react";
import { api } from "../api";
import { DRIVER_STATUS_LABEL } from "../fleet";
import type { ImportPreview, ImportResult, PreviewRow } from "../types";
import DropZone, { MAX_FILE_MB } from "./DropZone";
import { FileIcon } from "./Icons";
import Modal from "./Modal";

type NameOrder = "auto" | "first_last" | "last_first";

const SPREADSHEET = /\.(xlsx|xlsm|csv)$/i;

function plural(n: number, word: string) {
  return `${n} ${word}${n === 1 ? "" : "s"}`;
}

/** Upload the carrier's existing driver & truck spreadsheet, check the rows, import them. */
export default function ImportDialog({ onClose, onDone }: { onClose: () => void; onDone: () => void }) {
  const [file, setFile] = useState<File | null>(null);
  const [order, setOrder] = useState<NameOrder>("auto");
  const [preview, setPreview] = useState<ImportPreview | null>(null);
  const [skip, setSkip] = useState<Set<number>>(new Set()); // rows the user unticked
  const [swapped, setSwapped] = useState<Set<number>>(new Set()); // rows whose first and last name the user swapped
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<ImportResult | null>(null);

  const read = async (f: File, nameOrder: NameOrder) => {
    if (!SPREADSHEET.test(f.name)) {
      setError(`${f.name}: choose an Excel (.xlsx) or CSV file. In Google Sheets: File → Download → Microsoft Excel.`);
      return;
    }
    if (f.size > MAX_FILE_MB * 1024 * 1024) {
      setError(`${f.name}: larger than ${MAX_FILE_MB} MB.`);
      return;
    }
    setBusy(true);
    setError("");
    const form = new FormData();
    form.append("file", f);
    form.append("name_order", nameOrder);
    try {
      const out = await api<ImportPreview>("/import/preview", { method: "POST", form });
      setFile(f);
      setPreview(out);
      setSkip(new Set(out.rows.flatMap((r, i) => (r.ok ? [] : [i]))));
      setSwapped(new Set());
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const changeOrder = (value: NameOrder) => {
    setOrder(value);
    if (file) read(file, value);
  };

  const flip = (set: (f: (prev: Set<number>) => Set<number>) => void, i: number) =>
    set((prev) => {
      const next = new Set(prev);
      if (next.has(i)) next.delete(i);
      else next.add(i);
      return next;
    });

  // The rows as they will be saved: with the user's name swaps applied.
  const rows: PreviewRow[] =
    preview?.rows.map((r, i) =>
      swapped.has(i) && r.driver ? { ...r, driver: { ...r.driver, first_name: r.driver.last_name, last_name: r.driver.first_name } } : r,
    ) ?? [];
  const chosen = rows.filter((r, i) => r.ok && !skip.has(i));

  const save = async () => {
    setBusy(true);
    setError("");
    try {
      const rows = chosen.map(({ driver, truck, permits }) => ({ driver, truck, permits }));
      setResult(await api<ImportResult>("/import", { method: "POST", body: { rows } }));
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  if (result) {
    return (
      <Modal title="Import finished" onClose={onDone}>
        <div className="import-done">
          <p>
            <strong>Drivers:</strong> {result.drivers_added} added, {result.drivers_updated} updated.
          </p>
          <p>
            <strong>Trucks:</strong> {result.trucks_added} added, {result.trucks_updated} updated.
          </p>
          <p className="muted">Open a driver or a truck to check the details and fill in anything the sheet didn't have.</p>
        </div>
        <div className="form-actions">
          <span className="spacer" />
          <button className="btn btn-primary" onClick={onDone}>
            Done
          </button>
        </div>
      </Modal>
    );
  }

  const used = preview?.sheets.filter((s) => s.used) ?? [];
  const skipped = preview?.sheets.filter((s) => !s.used) ?? [];

  return (
    <Modal title="Import drivers and trucks" onClose={onClose} wide>
      <div className="import">
        <DropZone
          compact
          busy={busy}
          accept=".xlsx,.xlsm,.csv"
          onFiles={(files) => read(files[0], order)}
          icon={<FileIcon size={26} />}
          title={busy ? "Reading the file…" : file ? `${file.name} · drop another file to replace it` : "Drop your driver & truck list here"}
          hint="Excel (.xlsx) or CSV. From Google Sheets: File → Download → Microsoft Excel. One row per driver, with their truck on the same row."
        />

        <div className="import-options">
          <label>
            Names in the sheet are written
            <select value={order} onChange={(e) => changeOrder(e.target.value as NameOrder)} disabled={busy}>
              <option value="auto">Guess for each name (Sultanov Gayrat → Gayrat Sultanov)</option>
              <option value="first_last">First name first (John Smith)</option>
              <option value="last_first">Last name first (Smith John)</option>
            </select>
          </label>
          {preview && <span className="hint">Check the First and Last name columns below. Click ⇄ on a row to swap them.</span>}
        </div>

        {error && <div className="form-error">{error}</div>}

        {preview && (
          <>
            <div className="import-sheets">
              {used.map((s) => (
                <details key={s.name} className="import-sheet">
                  <summary>
                    Sheet <strong>“{s.name}”</strong>: {plural(preview.rows.filter((r) => r.sheet === s.name).length, "row")}
                    {s.status !== "active" && s.status && <> · drivers imported as <strong>{DRIVER_STATUS_LABEL[s.status].toLowerCase()}</strong></>}
                    {" · "}
                    {plural(s.columns.length, "column")} recognised
                  </summary>
                  <ul className="import-columns">
                    {s.columns.map((c) => (
                      <li key={c.header}>
                        {c.header} <span className="muted">→</span> <strong>{c.label}</strong>
                      </li>
                    ))}
                  </ul>
                  {s.ignored.length > 0 && <p className="muted">Not imported: {s.ignored.join(", ")}</p>}
                  {s.status === "terminated" && <p className="muted">Trucks on this sheet are not imported.</p>}
                </details>
              ))}
              {skipped.length > 0 && (
                <p className="muted">
                  Skipped (no driver or truck columns): {skipped.map((s) => `“${s.name}”`).join(", ")}
                </p>
              )}
            </div>

            <div className="table-wrap import-table">
              <table className="table">
                <thead>
                  <tr>
                    <th />
                    <th>Row</th>
                    <th>First name</th>
                    <th>Last name</th>
                    <th>Truck</th>
                    <th>Notes</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((r, i) => (
                    <ImportLine
                      key={i}
                      row={r}
                      on={r.ok && !skip.has(i)}
                      onToggle={() => flip(setSkip, i)}
                      onSwap={() => flip(setSwapped, i)}
                    />
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}

        <div className="form-actions">
          <span className="spacer" />
          <button type="button" className="btn btn-ghost" onClick={onClose}>
            Cancel
          </button>
          {preview && (
            <button className="btn btn-primary" onClick={save} disabled={busy || chosen.length === 0}>
              {busy ? "Working…" : `Import ${plural(chosen.length, "row")}`}
            </button>
          )}
        </div>
      </div>
    </Modal>
  );
}

function ActionTag({ action }: { action: "new" | "update" | null }) {
  if (!action) return null;
  return <span className={`tag ${action === "new" ? "tag-create" : "tag-update"}`}>{action === "new" ? "New" : "Update"}</span>;
}

interface LineProps {
  row: PreviewRow;
  on: boolean;
  onToggle: () => void;
  onSwap: () => void;
}

function ImportLine({ row, on, onToggle, onSwap }: LineProps) {
  const d = row.driver;
  const status = d?.status && d.status !== "active" ? DRIVER_STATUS_LABEL[d.status] : null;
  return (
    <tr className={on ? "" : "import-off"}>
      <td>
        <input type="checkbox" className="row-check" checked={on} disabled={!row.ok} onChange={onToggle} aria-label={`Import row ${row.row}`} />
      </td>
      <td className="muted nowrap">
        {row.sheet} · {row.row}
      </td>
      <td>
        {d ? (
          <span className="import-name">
            {d.first_name || <span className="muted">—</span>}
            <button type="button" className="swap-btn swap-small" onClick={onSwap} title="Swap first and last name" aria-label="Swap first and last name">
              ⇄
            </button>
          </span>
        ) : (
          <span className="muted">—</span>
        )}
      </td>
      <td>
        {d ? (
          <span className="import-name">
            {d.last_name || <span className="muted">—</span>} <ActionTag action={row.driver_action} />
            {status && <span className="tag">{status}</span>}
          </span>
        ) : (
          <span className="muted">—</span>
        )}
      </td>
      <td className="nowrap">
        {row.truck ? (
          <>
            #{row.truck.unit_number} <ActionTag action={row.truck_action} />
          </>
        ) : (
          <span className="muted">—</span>
        )}
      </td>
      <td className="import-issues">
        {row.issues.length === 0 ? (
          <span className="muted">OK</span>
        ) : (
          row.issues.map((text) => <div key={text}>{text}</div>)
        )}
      </td>
    </tr>
  );
}
