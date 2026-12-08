import { Fragment, useCallback, useEffect, useState, type FormEvent, type ReactNode } from "react";
import { api } from "../api";
import { useAuth, useCan } from "../auth";
import { PageHeader } from "../components/AppLayout";
import { ClipboardIcon, SearchIcon } from "../components/Icons";
import type { Company, FmcsaInspection, FmcsaReport } from "../types";
import { formatDate, formatDateTime } from "../utils";

const money = (n: number) => (n ? `$${n.toLocaleString()}` : "None");
const pct = (n: number | null) => (n === null ? "—" : `${n}%`);

export default function Safety() {
  const can = useCan();
  const { me, setCompany } = useAuth();
  const ownDot = me?.company.dot_number ?? "";
  const [input, setInput] = useState(ownDot);
  const [report, setReport] = useState<FmcsaReport | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const load = useCallback(async (dot: string, refresh = false) => {
    setLoading(true);
    setError("");
    try {
      setReport(await api<FmcsaReport>(`/fmcsa/carrier/${encodeURIComponent(dot)}${refresh ? "?refresh=true" : ""}`));
    } catch (e) {
      setReport(null);
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }, []);

  // Show the company's own record right away when we know its DOT number.
  useEffect(() => {
    if (ownDot) load(ownDot);
  }, [ownDot, load]);

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const dot = input.replace(/\D/g, "");
    if (!dot) return setError("Enter a USDOT number.");
    load(dot);
  };

  const saveAsMine = async () => {
    if (!me || !report) return;
    try {
      const company = await api<Company>("/company", {
        method: "PUT",
        body: {
          name: me.company.name,
          dot_number: report.dot_number,
          mc_number: me.company.mc_number || report.carrier.dockets[0] || null,
        },
      });
      setCompany(company);
    } catch (e) {
      setError((e as Error).message);
    }
  };

  return (
    <>
      <PageHeader
        title="Safety (FMCSA)"
        subtitle="Public FMCSA record for a carrier: authority, insurance, roadside inspections and violations."
      />

      <form className="toolbar dot-search" onSubmit={submit}>
        <label className="search">
          <SearchIcon size={18} />
          <input
            inputMode="numeric"
            placeholder="USDOT number, e.g. 1234567"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            aria-label="USDOT number"
          />
        </label>
        <button className="btn btn-primary" disabled={loading}>
          {loading ? "Looking up…" : "Look up"}
        </button>
        {report && !report.is_mine && ownDot && (
          <button type="button" className="btn btn-ghost" onClick={() => { setInput(ownDot); load(ownDot); }}>
            Back to my company
          </button>
        )}
      </form>

      {!ownDot && !report && !loading && !error && (
        <div className="panel empty">
          <ClipboardIcon size={40} />
          <p>
            Enter your USDOT number to see your safety record. You can save it to your company afterwards so it
            opens here automatically.
          </p>
        </div>
      )}

      {error && <div className="form-error">{error}</div>}
      {loading && !report && (
        <p className="muted">
          <span className="spinner spinner-inline" /> Downloading from FMCSA. This takes a few seconds the first time.
        </p>
      )}

      {report && (
        <div className={loading ? "is-loading" : ""}>
          {report.warning && <div className="notice">{report.warning}</div>}
          {!report.is_mine && !ownDot && can.admin && (
            <div className="scan-note save-dot">
              <p>Is this your company?</p>
              <button className="btn btn-primary btn-small" onClick={saveAsMine}>
                Save USDOT {report.dot_number} to my company
              </button>
            </div>
          )}
          <CarrierPanel r={report} />
          <InspectionStats r={report} />
          <div className="dash-grid safety-grid">
            <BasicsPanel r={report} />
            <TopViolations r={report} />
          </div>
          <InspectionsTable r={report} />
          <p className="source-note">
            Source: FMCSA Company Census, Licensing &amp; Insurance and SMS inspection files (public data, the
            inspection files cover 24 months and are updated about once a month). Downloaded{" "}
            {formatDateTime(report.fetched_at)}.{" "}
            <button className="link-arrow link-button" onClick={() => load(report.dot_number, true)} disabled={loading}>
              Refresh
            </button>
          </p>
        </div>
      )}
    </>
  );
}

function CarrierPanel({ r }: { r: FmcsaReport }) {
  const c = r.carrier;
  const facts: [string, ReactNode][] = [
    ["USDOT", r.dot_number],
    ["MC / docket", c.dockets.join(", ") || "—"],
    ["Operation", [c.operation, c.classification].filter(Boolean).join(" · ") || "—"],
    ["Address", [c.street, c.city, [c.state, c.zip].filter(Boolean).join(" ")].filter(Boolean).join(", ") || "—"],
    ["Power units", c.power_units],
    ["Drivers", c.drivers],
    [
      "MCS-150 updated",
      <span className={c.mcs150_overdue ? "expiry expiry-expired" : "expiry"}>
        {formatDate(c.mcs150_date)}
        {c.mcs150_overdue && " · update due"}
      </span>,
    ],
    ["Safety rating", c.safety_rating ? `${c.safety_rating} (${formatDate(c.safety_rating_date)})` : "Not rated"],
    ["Hazmat", c.hazmat ? "Yes" : "No"],
  ];

  return (
    <section className="panel carrier">
      <div className="carrier-head">
        <div>
          <h2>{c.legal_name}</h2>
          {c.dba_name && <p className="muted">DBA {c.dba_name}</p>}
        </div>
        <div className="carrier-tags">
          {r.is_mine && <span className="tag tag-update">Your company</span>}
          <span className={`tag ${c.status === "Active" ? "tag-active" : "tag-delete"}`}>USDOT {c.status}</span>
        </div>
      </div>

      <dl className="facts">
        {facts.map(([k, v]) => (
          <div key={k}>
            <dt>{k}</dt>
            <dd>{v}</dd>
          </div>
        ))}
      </dl>

      <h3 className="sub-title">Operating authority &amp; insurance</h3>
      {r.authority.length === 0 ? (
        <p className="muted">No operating authority on file (normal for private and intrastate carriers).</p>
      ) : (
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>Docket</th>
                <th>Authority</th>
                <th>Status</th>
                <th>Liability (BIPD) on file</th>
                <th>Required</th>
                <th>Cargo</th>
                <th>Bond</th>
              </tr>
            </thead>
            <tbody>
              {r.authority.map((a, i) => {
                const short = a.status === "Active" && a.bipd_required > 0 && a.bipd_on_file < a.bipd_required;
                return (
                  <tr key={`${a.docket}-${i}`}>
                    <td>
                      <strong>{a.docket ?? "—"}</strong>
                    </td>
                    <td>{a.type ?? "—"}</td>
                    <td>
                      <span className={`tag ${a.status === "Active" ? "tag-active" : "tag-delete"}`}>{a.status}</span>
                    </td>
                    <td className={short ? "text-danger" : ""}>{money(a.bipd_on_file)}</td>
                    <td>{money(a.bipd_required)}</td>
                    <td>{a.cargo_on_file ? "On file" : "—"}</td>
                    <td>{a.bond_on_file ? "On file" : "—"}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function InspectionStats({ r }: { r: FmcsaReport }) {
  const i = r.inspections;
  const range = i.first_date ? `${formatDate(i.first_date)} – ${formatDate(i.last_date)}` : "None in the last 24 months";
  return (
    <div className="stats stats-4">
      <Tile value={i.total} label="Inspections" sub={range} />
      <Tile
        value={pct(i.driver_oos_rate)}
        label="Driver out-of-service rate"
        sub={`${i.driver_oos} of ${i.driver_checked} driver inspections`}
        tone={i.driver_oos ? "warn" : undefined}
      />
      <Tile
        value={pct(i.vehicle_oos_rate)}
        label="Vehicle out-of-service rate"
        sub={`${i.vehicle_oos} of ${i.vehicle_checked} vehicle inspections`}
        tone={i.vehicle_oos ? "warn" : undefined}
      />
      <Tile
        value={r.violations_total}
        label="Violations"
        sub={`on ${i.with_violations} inspection${i.with_violations === 1 ? "" : "s"}`}
        tone={r.violations_total ? "warn" : undefined}
      />
    </div>
  );
}

function Tile(props: { value: ReactNode; label: string; sub: string; tone?: "warn" }) {
  return (
    <div className={`stat ${props.tone ? `stat-${props.tone}` : ""}`}>
      <span className="stat-value">{props.value}</span>
      <span className="stat-label">{props.label}</span>
      <small className="stat-sub">{props.sub}</small>
    </div>
  );
}

function BasicsPanel({ r }: { r: FmcsaReport }) {
  const max = Math.max(1, ...r.basics.map((b) => b.violations));
  return (
    <section className="panel">
      <h2 className="panel-title">Violations by category (BASIC)</h2>
      {r.basics.length === 0 ? (
        <p className="muted">No violations in the last 24 months.</p>
      ) : (
        <ul className="bars">
          {r.basics.map((b) => (
            <li key={b.name}>
              <div className="bar-label">
                <span>{b.name}</span>
                <b>
                  {b.violations}
                  {b.oos > 0 && <small> · {b.oos} OOS</small>}
                </b>
              </div>
              <div className="bar">
                <i style={{ width: `${(b.violations / max) * 100}%` }} />
                <i className="bar-oos" style={{ width: `${(b.oos / max) * 100}%` }} />
              </div>
            </li>
          ))}
        </ul>
      )}
      {r.basics.length > 0 && (
        <div className="legend bar-legend">
          <span className="key">All violations</span>
          <span className="key key-oos">Out-of-service</span>
        </div>
      )}
    </section>
  );
}

function TopViolations({ r }: { r: FmcsaReport }) {
  return (
    <section className="panel">
      <h2 className="panel-title">Most common violations</h2>
      {r.top_violations.length === 0 ? (
        <p className="muted">Nothing to show.</p>
      ) : (
        <ol className="top-viol">
          {r.top_violations.map((v) => (
            <li key={v.code}>
              <span className="count">{v.count}×</span>
              <div>
                <strong>{v.description || v.code}</strong>
                <small>
                  {v.code} · {v.basic}
                  {v.oos > 0 && ` · ${v.oos} out-of-service`}
                </small>
              </div>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

function InspectionsTable({ r }: { r: FmcsaReport }) {
  const [open, setOpen] = useState<string | null>(null);
  const [onlyIssues, setOnlyIssues] = useState(false);
  const rows = r.recent.filter((i) => !onlyIssues || i.violations.length || i.driver_oos || i.vehicle_oos);

  return (
    <section className="inspections">
      <div className="toolbar">
        <h2 className="panel-title plain">Roadside inspections</h2>
        <label className="check">
          <input type="checkbox" checked={onlyIssues} onChange={(e) => setOnlyIssues(e.target.checked)} />
          Only with violations
        </label>
      </div>
      <div className="table-wrap">
        <table className="table">
          <thead>
            <tr>
              <th>Date</th>
              <th>State</th>
              <th>Level</th>
              <th>Unit</th>
              <th className="right">Violations</th>
              <th>Result</th>
            </tr>
          </thead>
          <tbody>
            {rows.length === 0 && (
              <tr>
                <td colSpan={6} className="empty-row">
                  {r.recent.length === 0 ? "No inspections in the last 24 months." : "No inspections with violations."}
                </td>
              </tr>
            )}
            {rows.map((i) => (
              <Fragment key={i.id}>
                <tr
                  className={i.violations.length ? "clickable" : ""}
                  onClick={() => i.violations.length && setOpen(open === i.id ? null : i.id)}
                  aria-expanded={i.violations.length ? open === i.id : undefined}
                >
                  <td className="nowrap">
                    <strong>{formatDate(i.date)}</strong>
                    {i.report_number && <span className="sub">#{i.report_number}</span>}
                  </td>
                  <td>{i.state ?? "—"}</td>
                  <td className="nowrap">{i.level_name}</td>
                  <td>
                    {i.unit ?? "—"}
                    {r.truck_matches[i.id] && <span className="tag tag-update match">{r.truck_matches[i.id]}</span>}
                    {i.plate && <span className="sub">Plate {i.plate}</span>}
                  </td>
                  <td className="right">
                    {i.violations.length ? (
                      <span className={`toggle ${open === i.id ? "open" : ""}`}>{i.violations.length}</span>
                    ) : (
                      "0"
                    )}
                  </td>
                  <td>
                    <Result i={i} />
                  </td>
                </tr>
                {open === i.id && (
                  <tr className="viol-row">
                    <td colSpan={6}>
                      <ul className="viol-list">
                        {i.violations.map((v, n) => (
                          <li key={n} className={v.oos ? "is-oos" : ""}>
                            <div>
                              <strong>{v.description || v.code}</strong>
                              <small>
                                {v.code} · {v.basic}
                                {v.unit && ` · ${v.unit}`}
                              </small>
                            </div>
                            {v.oos && <span className="tag tag-delete">Out of service</span>}
                          </li>
                        ))}
                      </ul>
                    </td>
                  </tr>
                )}
              </Fragment>
            ))}
          </tbody>
        </table>
      </div>
      {r.inspections.total > r.recent.length && (
        <p className="muted small-note">
          Showing the latest {r.recent.length} of {r.inspections.total} inspections. The totals above count all of them.
        </p>
      )}
    </section>
  );
}

function Result({ i }: { i: FmcsaInspection }) {
  const oos = [i.driver_oos && "Driver", i.vehicle_oos && "Vehicle", i.hazmat_oos && "Hazmat"].filter(Boolean);
  if (oos.length) return <span className="tag tag-delete">{oos.join(" + ")} OOS</span>;
  if (i.violations.length) return <span className="tag tag-warn">Violations</span>;
  return <span className="tag tag-active">Clean</span>;
}
