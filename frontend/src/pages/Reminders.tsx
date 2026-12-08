import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api } from "../api";
import { PageHeader } from "../components/AppLayout";
import { BellIcon } from "../components/Icons";
import type { ReminderRun, ReminderStatus } from "../types";
import { daysLabel, formatDate, formatDateTime } from "../utils";

const DAY_OPTIONS = [60, 30, 14, 7, 3, 1];

const TRIGGER_LABEL: Record<ReminderRun["trigger"], string> = {
  daily: "Daily email",
  manual: "Sent now",
  test: "Test email",
};

const STATUS: Record<ReminderRun["status"], { label: string; cls: string }> = {
  sent: { label: "Sent", cls: "tag-active" },
  failed: { label: "Failed", cls: "tag-delete" },
  nothing_due: { label: "Nothing due", cls: "" },
};

function hourLabel(hour: number) {
  return new Date(2000, 0, 1, hour).toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" });
}

export default function Reminders() {
  const [status, setStatus] = useState<ReminderStatus | null>(null);
  const [history, setHistory] = useState<ReminderRun[]>([]);
  const [error, setError] = useState("");
  const [note, setNote] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState<"" | "save" | "test" | "send">("");

  // Form state
  const [enabled, setEnabled] = useState(true);
  const [emails, setEmails] = useState("");
  const [days, setDays] = useState<number[]>([]);

  const load = useCallback(async () => {
    try {
      const [s, h] = await Promise.all([api<ReminderStatus>("/reminders"), api<ReminderRun[]>("/reminders/history")]);
      setStatus(s);
      setHistory(h);
      return s;
    } catch (e) {
      setError((e as Error).message);
      return null;
    }
  }, []);

  useEffect(() => {
    load().then((s) => {
      if (!s) return;
      setEnabled(s.settings.enabled);
      setEmails(s.settings.emails.join(", "));
      setDays(s.settings.days);
    });
  }, [load]);

  const toggleDay = (d: number) => setDays((cur) => (cur.includes(d) ? cur.filter((x) => x !== d) : [...cur, d]));

  const save = async (e: FormEvent) => {
    e.preventDefault();
    if (!days.length) return setNote({ ok: false, text: "Pick at least one reminder day." });
    setBusy("save");
    setNote(null);
    try {
      const list = emails.split(/[,;\s]+/).filter(Boolean);
      const s = await api<ReminderStatus>("/reminders", { method: "PUT", body: { enabled, emails: list, days } });
      setStatus(s);
      setEmails(s.settings.emails.join(", "));
      setDays(s.settings.days);
      setNote({ ok: true, text: "Reminder settings saved." });
    } catch (err) {
      setNote({ ok: false, text: (err as Error).message });
    } finally {
      setBusy("");
    }
  };

  const run = async (kind: "test" | "send") => {
    setBusy(kind);
    setNote(null);
    try {
      const r = await api<ReminderRun>(kind === "test" ? "/reminders/test" : "/reminders/send-now", { method: "POST" });
      setNote({
        ok: true,
        text:
          r.status === "nothing_due"
            ? "Nothing new to remind about, so no email was sent."
            : kind === "test"
              ? `Test email sent to ${r.recipients}.`
              : `Reminder email sent to ${r.recipients} (${r.items} item${r.items === 1 ? "" : "s"}).`,
      });
    } catch (err) {
      setNote({ ok: false, text: (err as Error).message });
    } finally {
      setBusy("");
      load();
    }
  };

  const options = [...new Set([...DAY_OPTIONS, ...days])].sort((a, b) => b - a);
  const recipients = emails.trim() ? emails : status?.default_emails.join(", ");

  return (
    <>
      <PageHeader title="Reminders" subtitle="We email you before anything expires, so nothing slips through." />
      {error && <div className="form-error">{error}</div>}
      {!status && !error && <p className="muted">Loading…</p>}

      {status && (
        <>
          {!status.email_configured && (
            <div className="notice">
              <strong>Email isn't set up yet, so nothing is sent.</strong> Add your email provider's SMTP settings to{" "}
              <code>backend/.env</code> (see the README) and restart the backend. You can still choose the settings
              below.
            </div>
          )}

          <div className="dash-grid reminders-grid">
            <section className="panel">
              <h2 className="panel-title">Settings</h2>
              <form className="form reminder-form" onSubmit={save}>
                <label className="check switch">
                  <input type="checkbox" checked={enabled} onChange={(e) => setEnabled(e.target.checked)} />
                  Send email reminders
                </label>

                <label>
                  Send to
                  <input
                    value={emails}
                    onChange={(e) => setEmails(e.target.value)}
                    placeholder={status.default_emails.join(", ")}
                    disabled={!enabled}
                  />
                  <small className="help">
                    Separate addresses with commas. Leave empty to send to the account owner
                    {status.default_emails.length > 1 ? "s" : ""}.
                  </small>
                </label>

                <fieldset className="form-group" disabled={!enabled}>
                  <legend>Remind before expiry</legend>
                  <div className="day-options">
                    {options.map((d) => (
                      <label key={d} className={`day-chip ${days.includes(d) ? "on" : ""}`}>
                        <input type="checkbox" checked={days.includes(d)} onChange={() => toggleDay(d)} />
                        {d} day{d === 1 ? "" : "s"}
                      </label>
                    ))}
                  </div>
                  <small className="help">
                    Also on the day it expires, then once a week for 8 weeks while it stays expired. Each reminder
                    is sent once, in one daily email at {hourLabel(status.send_hour)}.
                  </small>
                </fieldset>

                {note && (
                  <div className={`scan-note ${note.ok ? "scan-ok" : "scan-error"}`} role="status">
                    <p>{note.text}</p>
                  </div>
                )}

                <div className="form-actions">
                  <button className="btn btn-primary" disabled={busy !== ""}>
                    {busy === "save" ? "Saving…" : "Save"}
                  </button>
                  <span className="spacer" />
                  <button
                    type="button"
                    className="btn btn-ghost"
                    onClick={() => run("test")}
                    disabled={busy !== "" || !status.email_configured}
                    title={status.email_configured ? `Sends to ${recipients}` : "Email isn't set up"}
                  >
                    {busy === "test" ? "Sending…" : "Send test email"}
                  </button>
                </div>
              </form>
            </section>

            <section className="panel">
              <h2 className="panel-title">Next email</h2>
              {status.pending.length === 0 ? (
                <div className="empty">
                  <BellIcon size={36} />
                  <p>Nothing new to remind about right now.</p>
                </div>
              ) : (
                <>
                  <ul className="alert-list">
                    {status.pending.map((p) => (
                      <li key={`${p.kind}-${p.entity_id}-${p.item}`} className={`alert-item alert-${p.status}`}>
                        <div>
                          <strong>{p.name}</strong>
                          <span>
                            {p.item} {p.days_left < 0 ? "expired" : "expires"} {daysLabel(p.days_left)}
                          </span>
                        </div>
                        <div className="alert-side">
                          <small>{formatDate(p.due_date)}</small>
                          <small className="step">{p.step_label}</small>
                        </div>
                      </li>
                    ))}
                  </ul>
                  <button
                    className="btn btn-primary btn-block send-now"
                    onClick={() => run("send")}
                    disabled={busy !== "" || !status.email_configured || !status.settings.enabled}
                  >
                    {busy === "send" ? "Sending…" : "Send these now"}
                  </button>
                </>
              )}
              <p className="muted small-note">
                {status.settings.enabled
                  ? `Goes out daily at ${hourLabel(status.send_hour)} to ${recipients}.`
                  : "Reminders are off."}
              </p>
            </section>
          </div>

          <h2 className="panel-title plain history-title">History</h2>
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>When</th>
                  <th>Type</th>
                  <th>Result</th>
                  <th className="right">Items</th>
                  <th>Sent to</th>
                  <th>Details</th>
                </tr>
              </thead>
              <tbody>
                {history.length === 0 && (
                  <tr>
                    <td colSpan={6} className="empty-row">
                      No reminder emails yet.
                    </td>
                  </tr>
                )}
                {history.map((h) => (
                  <tr key={h.id}>
                    <td className="nowrap">{formatDateTime(h.created_at)}</td>
                    <td>{TRIGGER_LABEL[h.trigger]}</td>
                    <td>
                      <span className={`tag ${STATUS[h.status].cls}`}>{STATUS[h.status].label}</span>
                    </td>
                    <td className="right">{h.trigger === "test" ? "—" : h.items}</td>
                    <td>{h.recipients || "—"}</td>
                    <td className={h.status === "failed" ? "text-danger" : "muted"}>{h.detail}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </>
  );
}
