import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { api } from "../api";
import { useCan } from "../auth";
import { PageHeader } from "../components/AppLayout";
import { BellIcon } from "../components/Icons";
import type { Channel, ReminderRun, ReminderStatus, TelegramLink } from "../types";
import { daysLabel, formatDate, formatDateTime } from "../utils";

const DAY_OPTIONS = [60, 30, 14, 7, 3, 1];

const TRIGGER_LABEL: Record<ReminderRun["trigger"], string> = {
  daily: "Daily",
  manual: "Sent now",
  test: "Test",
};

const CHANNEL_LABEL: Record<Channel, string> = { email: "Email", telegram: "Telegram" };

const STATUS: Record<ReminderRun["status"], { label: string; cls: string }> = {
  sent: { label: "Sent", cls: "tag-active" },
  failed: { label: "Failed", cls: "tag-delete" },
  nothing_due: { label: "Nothing due", cls: "" },
};

function hourLabel(hour: number) {
  return new Date(2000, 0, 1, hour).toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" });
}

type Busy = "" | "save" | "test" | "send" | "link" | "tg-test" | `remove-${number}`;

export default function Reminders() {
  const can = useCan();
  const [status, setStatus] = useState<ReminderStatus | null>(null);
  const [history, setHistory] = useState<ReminderRun[]>([]);
  const [error, setError] = useState("");
  const [note, setNote] = useState<{ ok: boolean; text: string } | null>(null);
  const [tgNote, setTgNote] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState<Busy>("");
  const [link, setLink] = useState<TelegramLink | null>(null);
  const chatCount = useRef(0);

  // Form state
  const [enabled, setEnabled] = useState(true);
  const [emailEnabled, setEmailEnabled] = useState(true);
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
      setEmailEnabled(s.settings.email_enabled);
      setEmails(s.settings.emails.join(", "));
      setDays(s.settings.days);
    });
  }, [load]);

  // While a "Connect Telegram" link is open, check every few seconds whether a chat was connected.
  useEffect(() => {
    if (!link) return;
    const timer = window.setInterval(async () => {
      if (new Date(link.expires_at).getTime() < Date.now()) {
        setLink(null);
        return;
      }
      const s = await load();
      if (s && s.telegram.chats.length > chatCount.current) {
        const newest = s.telegram.chats[s.telegram.chats.length - 1];
        setLink(null);
        setTgNote({ ok: true, text: `Connected: ${newest.title}. Reminders will arrive there.` });
      }
    }, 3000);
    return () => window.clearInterval(timer);
  }, [link, load]);

  const toggleDay = (d: number) => setDays((cur) => (cur.includes(d) ? cur.filter((x) => x !== d) : [...cur, d]));

  const save = async (e: FormEvent) => {
    e.preventDefault();
    if (!days.length) return setNote({ ok: false, text: "Pick at least one reminder day." });
    setBusy("save");
    setNote(null);
    try {
      const list = emails.split(/[,;\s]+/).filter(Boolean);
      const s = await api<ReminderStatus>("/reminders", {
        method: "PUT",
        body: { enabled, email_enabled: emailEnabled, emails: list, days },
      });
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

  const testEmail = async () => {
    setBusy("test");
    setNote(null);
    try {
      const r = await api<ReminderRun>("/reminders/test", { method: "POST" });
      setNote({ ok: true, text: `Test email sent to ${r.recipients}.` });
    } catch (err) {
      setNote({ ok: false, text: (err as Error).message });
    } finally {
      setBusy("");
      load();
    }
  };

  const sendNow = async () => {
    setBusy("send");
    setNote(null);
    try {
      const runs = await api<ReminderRun[]>("/reminders/send-now", { method: "POST" });
      const parts = runs.map((r) => {
        const via = CHANNEL_LABEL[r.channel ?? "email"];
        if (r.status === "sent") return `${via}: sent to ${r.recipients} (${r.items} item${r.items === 1 ? "" : "s"}).`;
        if (r.status === "failed") return `${via}: failed. ${r.detail}`;
        return `${via}: nothing new to send.`;
      });
      setNote({ ok: runs.every((r) => r.status !== "failed"), text: parts.join(" ") });
    } catch (err) {
      setNote({ ok: false, text: (err as Error).message });
    } finally {
      setBusy("");
      load();
    }
  };

  const connect = async () => {
    setBusy("link");
    setTgNote(null);
    try {
      chatCount.current = status?.telegram.chats.length ?? 0;
      setLink(await api<TelegramLink>("/reminders/telegram/link", { method: "POST" }));
    } catch (err) {
      setTgNote({ ok: false, text: (err as Error).message });
    } finally {
      setBusy("");
    }
  };

  const testTelegram = async () => {
    setBusy("tg-test");
    setTgNote(null);
    try {
      const r = await api<ReminderRun>("/reminders/telegram/test", { method: "POST" });
      setTgNote({ ok: true, text: `Test message sent to ${r.recipients}.${r.detail !== "Test message" ? " " + r.detail : ""}` });
    } catch (err) {
      setTgNote({ ok: false, text: (err as Error).message });
    } finally {
      setBusy("");
      load();
    }
  };

  const removeChat = async (id: number, title: string) => {
    if (!window.confirm(`Stop sending reminders to ${title}?`)) return;
    setBusy(`remove-${id}`);
    setTgNote(null);
    try {
      await api(`/reminders/telegram/chats/${id}`, { method: "DELETE" });
    } catch (err) {
      setTgNote({ ok: false, text: (err as Error).message });
    } finally {
      setBusy("");
      load();
    }
  };

  if (!status) {
    return (
      <>
        <PageHeader title="Reminders" subtitle="We message you before anything expires, so nothing slips through." />
        {error ? <div className="form-error">{error}</div> : <p className="muted">Loading…</p>}
      </>
    );
  }

  const tg = status.telegram;
  const options = [...new Set([...DAY_OPTIONS, ...days])].sort((a, b) => b - a);
  const recipients = emails.trim() ? emails : status.default_emails.join(", ");
  const s = status.settings;
  const ready: Channel[] = [];
  if (s.enabled && s.email_enabled && status.email_configured) ready.push("email");
  if (s.enabled && tg.configured && tg.chats.length) ready.push("telegram");
  const where = [
    ready.includes("email") && `email to ${s.emails.join(", ") || status.default_emails.join(", ")}`,
    ready.includes("telegram") && `Telegram (${tg.chats.map((c) => c.title).join(", ")})`,
  ].filter(Boolean);

  return (
    <>
      <PageHeader title="Reminders" subtitle="We message you before anything expires, so nothing slips through." />
      {error && <div className="form-error">{error}</div>}

      <div className="dash-grid reminders-grid">
        <div className="reminders-col">
          <section className="panel">
            <h2 className="panel-title">Settings</h2>
            <form className="form reminder-form" onSubmit={save}>
              {!can.admin && <p className="muted">Only admins can change reminder settings.</p>}
              <fieldset className="contents" disabled={!can.admin}>
                <label className="check switch">
                  <input type="checkbox" checked={enabled} onChange={(e) => setEnabled(e.target.checked)} />
                  Send reminders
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
                    Also on the day it expires, then once a week for 8 weeks while it stays expired. Each reminder is
                    sent once, in one daily message at {hourLabel(status.send_hour)}.
                  </small>
                </fieldset>

                <fieldset className="form-group" disabled={!enabled}>
                  <legend>Email</legend>
                  {!status.email_configured && (
                    <div className="notice">
                      <strong>Email isn't set up yet.</strong> Add your email provider's SMTP settings to{" "}
                      <code>backend/.env</code> (see the README) and restart the backend.
                    </div>
                  )}
                  <label className="check switch">
                    <input type="checkbox" checked={emailEnabled} onChange={(e) => setEmailEnabled(e.target.checked)} />
                    Send email reminders
                  </label>
                  <label>
                    Send to
                    <input
                      value={emails}
                      onChange={(e) => setEmails(e.target.value)}
                      placeholder={status.default_emails.join(", ")}
                      disabled={!emailEnabled}
                    />
                    <small className="help">
                      Separate addresses with commas. Leave empty to send to the account owner
                      {status.default_emails.length > 1 ? "s" : ""}.
                    </small>
                  </label>
                </fieldset>

                {note && (
                  <div className={`scan-note ${note.ok ? "scan-ok" : "scan-error"}`} role="status">
                    <p>{note.text}</p>
                  </div>
                )}

                {can.admin && (
                  <div className="form-actions">
                    <button className="btn btn-primary" disabled={busy !== ""}>
                      {busy === "save" ? "Saving…" : "Save"}
                    </button>
                    <span className="spacer" />
                    <button
                      type="button"
                      className="btn btn-ghost"
                      onClick={testEmail}
                      disabled={busy !== "" || !status.email_configured}
                      title={status.email_configured ? `Sends to ${recipients}` : "Email isn't set up"}
                    >
                      {busy === "test" ? "Sending…" : "Send test email"}
                    </button>
                  </div>
                )}
              </fieldset>
            </form>
          </section>

          <section className="panel">
            <h2 className="panel-title">Telegram</h2>
            {!tg.configured ? (
              <div className="notice">
                <strong>Telegram isn't set up yet.</strong> In Telegram, message <code>@BotFather</code>, send{" "}
                <code>/newbot</code> and copy the token it gives you. Put it in <code>backend/.env</code> as{" "}
                <code>TELEGRAM_BOT_TOKEN=…</code> and restart the backend.
              </div>
            ) : (
              <>
                {tg.chats.length === 0 ? (
                  <p className="muted">
                    No chats connected yet. Connect your own Telegram, or a group so your whole safety team gets the
                    reminders.
                  </p>
                ) : (
                  <ul className="tg-chats">
                    {tg.chats.map((c) => (
                      <li key={c.id}>
                        <div>
                          <strong>{c.title}</strong>
                          <small>
                            {c.kind === "private" ? "Private chat" : "Group"} · connected{" "}
                            {new Date(c.created_at).toLocaleDateString(undefined, {
                              year: "numeric",
                              month: "short",
                              day: "numeric",
                            })}
                          </small>
                        </div>
                        {can.admin && (
                          <button
                            type="button"
                            className="btn btn-ghost"
                            onClick={() => removeChat(c.id, c.title)}
                            disabled={busy !== ""}
                          >
                            {busy === `remove-${c.id}` ? "Removing…" : "Remove"}
                          </button>
                        )}
                      </li>
                    ))}
                  </ul>
                )}

                {link && (
                  <div className="tg-link">
                    <p>
                      Open the link and press <strong>Start</strong> in Telegram. This page updates when the chat is
                      connected. The link works once, for 30 minutes.
                    </p>
                    <div className="tg-link-actions">
                      <a className="btn btn-primary" href={link.url} target="_blank" rel="noreferrer">
                        Open in Telegram
                      </a>
                      <a className="btn btn-ghost" href={link.group_url} target="_blank" rel="noreferrer">
                        Add to a group
                      </a>
                      <button type="button" className="link-button muted" onClick={() => setLink(null)}>
                        Cancel
                      </button>
                    </div>
                  </div>
                )}

                {tgNote && (
                  <div className={`scan-note ${tgNote.ok ? "scan-ok" : "scan-error"}`} role="status">
                    <p>{tgNote.text}</p>
                  </div>
                )}

                {can.admin && (
                  <div className="form-actions">
                    {!link && (
                      <button type="button" className="btn btn-primary" onClick={connect} disabled={busy !== ""}>
                        {busy === "link" ? "Getting link…" : tg.chats.length ? "Connect another chat" : "Connect Telegram"}
                      </button>
                    )}
                    <span className="spacer" />
                    <button
                      type="button"
                      className="btn btn-ghost"
                      onClick={testTelegram}
                      disabled={busy !== "" || tg.chats.length === 0}
                    >
                      {busy === "tg-test" ? "Sending…" : "Send test message"}
                    </button>
                  </div>
                )}
              </>
            )}
          </section>
        </div>

        <section className="panel">
          <h2 className="panel-title">Next reminders</h2>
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
                      {ready.length > 0 && (
                        <span className="channel-tags">
                          {p.channels.map((c) => (
                            <span key={c} className={`channel-tag channel-${c}`}>
                              {CHANNEL_LABEL[c]}
                            </span>
                          ))}
                        </span>
                      )}
                    </div>
                  </li>
                ))}
              </ul>
              {can.admin && (
                <button
                  className="btn btn-primary btn-block send-now"
                  onClick={sendNow}
                  disabled={busy !== "" || ready.length === 0}
                >
                  {busy === "send" ? "Sending…" : "Send these now"}
                </button>
              )}
            </>
          )}
          <p className="muted small-note">
            {!s.enabled
              ? "Reminders are off."
              : where.length
                ? `Goes out daily at ${hourLabel(status.send_hour)} by ${where.join(" and ")}.`
                : "Nothing will be sent until email is set up or a Telegram chat is connected."}
          </p>
        </section>
      </div>

      <h2 className="panel-title plain history-title">History</h2>
      <div className="table-wrap">
        <table className="table">
          <thead>
            <tr>
              <th>When</th>
              <th>Channel</th>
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
                <td colSpan={7} className="empty-row">
                  No reminders sent yet.
                </td>
              </tr>
            )}
            {history.map((h) => (
              <tr key={h.id}>
                <td className="nowrap">{formatDateTime(h.created_at)}</td>
                <td>
                  <span className={`channel-tag channel-${h.channel ?? "email"}`}>
                    {CHANNEL_LABEL[h.channel ?? "email"]}
                  </span>
                </td>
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
  );
}
