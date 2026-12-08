import { jsx as _jsx, jsxs as _jsxs, Fragment as _Fragment } from "react/jsx-runtime";
import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import { PageHeader } from "../components/AppLayout";
import { BellIcon } from "../components/Icons";
import { daysLabel, formatDate, formatDateTime } from "../utils";
const DAY_OPTIONS = [60, 30, 14, 7, 3, 1];
const TRIGGER_LABEL = {
    daily: "Daily email",
    manual: "Sent now",
    test: "Test email",
};
const STATUS = {
    sent: { label: "Sent", cls: "tag-active" },
    failed: { label: "Failed", cls: "tag-delete" },
    nothing_due: { label: "Nothing due", cls: "" },
};
function hourLabel(hour) {
    return new Date(2000, 0, 1, hour).toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" });
}
export default function Reminders() {
    const [status, setStatus] = useState(null);
    const [history, setHistory] = useState([]);
    const [error, setError] = useState("");
    const [note, setNote] = useState(null);
    const [busy, setBusy] = useState("");
    // Form state
    const [enabled, setEnabled] = useState(true);
    const [emails, setEmails] = useState("");
    const [days, setDays] = useState([]);
    const load = useCallback(async () => {
        try {
            const [s, h] = await Promise.all([api("/reminders"), api("/reminders/history")]);
            setStatus(s);
            setHistory(h);
            return s;
        }
        catch (e) {
            setError(e.message);
            return null;
        }
    }, []);
    useEffect(() => {
        load().then((s) => {
            if (!s)
                return;
            setEnabled(s.settings.enabled);
            setEmails(s.settings.emails.join(", "));
            setDays(s.settings.days);
        });
    }, [load]);
    const toggleDay = (d) => setDays((cur) => (cur.includes(d) ? cur.filter((x) => x !== d) : [...cur, d]));
    const save = async (e) => {
        e.preventDefault();
        if (!days.length)
            return setNote({ ok: false, text: "Pick at least one reminder day." });
        setBusy("save");
        setNote(null);
        try {
            const list = emails.split(/[,;\s]+/).filter(Boolean);
            const s = await api("/reminders", { method: "PUT", body: { enabled, emails: list, days } });
            setStatus(s);
            setEmails(s.settings.emails.join(", "));
            setDays(s.settings.days);
            setNote({ ok: true, text: "Reminder settings saved." });
        }
        catch (err) {
            setNote({ ok: false, text: err.message });
        }
        finally {
            setBusy("");
        }
    };
    const run = async (kind) => {
        setBusy(kind);
        setNote(null);
        try {
            const r = await api(kind === "test" ? "/reminders/test" : "/reminders/send-now", { method: "POST" });
            setNote({
                ok: true,
                text: r.status === "nothing_due"
                    ? "Nothing new to remind about, so no email was sent."
                    : kind === "test"
                        ? `Test email sent to ${r.recipients}.`
                        : `Reminder email sent to ${r.recipients} (${r.items} item${r.items === 1 ? "" : "s"}).`,
            });
        }
        catch (err) {
            setNote({ ok: false, text: err.message });
        }
        finally {
            setBusy("");
            load();
        }
    };
    const options = [...new Set([...DAY_OPTIONS, ...days])].sort((a, b) => b - a);
    const recipients = emails.trim() ? emails : status?.default_emails.join(", ");
    return (_jsxs(_Fragment, { children: [_jsx(PageHeader, { title: "Reminders", subtitle: "We email you before anything expires, so nothing slips through." }), error && _jsx("div", { className: "form-error", children: error }), !status && !error && _jsx("p", { className: "muted", children: "Loading\u2026" }), status && (_jsxs(_Fragment, { children: [!status.email_configured && (_jsxs("div", { className: "notice", children: [_jsx("strong", { children: "Email isn't set up yet, so nothing is sent." }), " Add your email provider's SMTP settings to", " ", _jsx("code", { children: "backend/.env" }), " (see the README) and restart the backend. You can still choose the settings below."] })), _jsxs("div", { className: "dash-grid reminders-grid", children: [_jsxs("section", { className: "panel", children: [_jsx("h2", { className: "panel-title", children: "Settings" }), _jsxs("form", { className: "form reminder-form", onSubmit: save, children: [_jsxs("label", { className: "check switch", children: [_jsx("input", { type: "checkbox", checked: enabled, onChange: (e) => setEnabled(e.target.checked) }), "Send email reminders"] }), _jsxs("label", { children: ["Send to", _jsx("input", { value: emails, onChange: (e) => setEmails(e.target.value), placeholder: status.default_emails.join(", "), disabled: !enabled }), _jsxs("small", { className: "help", children: ["Separate addresses with commas. Leave empty to send to the account owner", status.default_emails.length > 1 ? "s" : "", "."] })] }), _jsxs("fieldset", { className: "form-group", disabled: !enabled, children: [_jsx("legend", { children: "Remind before expiry" }), _jsx("div", { className: "day-options", children: options.map((d) => (_jsxs("label", { className: `day-chip ${days.includes(d) ? "on" : ""}`, children: [_jsx("input", { type: "checkbox", checked: days.includes(d), onChange: () => toggleDay(d) }), d, " day", d === 1 ? "" : "s"] }, d))) }), _jsxs("small", { className: "help", children: ["Also on the day it expires, then once a week for 8 weeks while it stays expired. Each reminder is sent once, in one daily email at ", hourLabel(status.send_hour), "."] })] }), note && (_jsx("div", { className: `scan-note ${note.ok ? "scan-ok" : "scan-error"}`, role: "status", children: _jsx("p", { children: note.text }) })), _jsxs("div", { className: "form-actions", children: [_jsx("button", { className: "btn btn-primary", disabled: busy !== "", children: busy === "save" ? "Saving…" : "Save" }), _jsx("span", { className: "spacer" }), _jsx("button", { type: "button", className: "btn btn-ghost", onClick: () => run("test"), disabled: busy !== "" || !status.email_configured, title: status.email_configured ? `Sends to ${recipients}` : "Email isn't set up", children: busy === "test" ? "Sending…" : "Send test email" })] })] })] }), _jsxs("section", { className: "panel", children: [_jsx("h2", { className: "panel-title", children: "Next email" }), status.pending.length === 0 ? (_jsxs("div", { className: "empty", children: [_jsx(BellIcon, { size: 36 }), _jsx("p", { children: "Nothing new to remind about right now." })] })) : (_jsxs(_Fragment, { children: [_jsx("ul", { className: "alert-list", children: status.pending.map((p) => (_jsxs("li", { className: `alert-item alert-${p.status}`, children: [_jsxs("div", { children: [_jsx("strong", { children: p.name }), _jsxs("span", { children: [p.item, " ", p.days_left < 0 ? "expired" : "expires", " ", daysLabel(p.days_left)] })] }), _jsxs("div", { className: "alert-side", children: [_jsx("small", { children: formatDate(p.due_date) }), _jsx("small", { className: "step", children: p.step_label })] })] }, `${p.kind}-${p.entity_id}-${p.item}`))) }), _jsx("button", { className: "btn btn-primary btn-block send-now", onClick: () => run("send"), disabled: busy !== "" || !status.email_configured || !status.settings.enabled, children: busy === "send" ? "Sending…" : "Send these now" })] })), _jsx("p", { className: "muted small-note", children: status.settings.enabled
                                            ? `Goes out daily at ${hourLabel(status.send_hour)} to ${recipients}.`
                                            : "Reminders are off." })] })] }), _jsx("h2", { className: "panel-title plain history-title", children: "History" }), _jsx("div", { className: "table-wrap", children: _jsxs("table", { className: "table", children: [_jsx("thead", { children: _jsxs("tr", { children: [_jsx("th", { children: "When" }), _jsx("th", { children: "Type" }), _jsx("th", { children: "Result" }), _jsx("th", { className: "right", children: "Items" }), _jsx("th", { children: "Sent to" }), _jsx("th", { children: "Details" })] }) }), _jsxs("tbody", { children: [history.length === 0 && (_jsx("tr", { children: _jsx("td", { colSpan: 6, className: "empty-row", children: "No reminder emails yet." }) })), history.map((h) => (_jsxs("tr", { children: [_jsx("td", { className: "nowrap", children: formatDateTime(h.created_at) }), _jsx("td", { children: TRIGGER_LABEL[h.trigger] }), _jsx("td", { children: _jsx("span", { className: `tag ${STATUS[h.status].cls}`, children: STATUS[h.status].label }) }), _jsx("td", { className: "right", children: h.trigger === "test" ? "—" : h.items }), _jsx("td", { children: h.recipients || "—" }), _jsx("td", { className: h.status === "failed" ? "text-danger" : "muted", children: h.detail })] }, h.id)))] })] }) })] }))] }));
}
