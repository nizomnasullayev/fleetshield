import { useCallback, useEffect, useState, type FormEvent } from "react";
import { api } from "../api";
import { ROLE_LABEL, useAuth, useCan } from "../auth";
import { PageHeader } from "../components/AppLayout";
import type { InviteCreated, Member, Role, Team as TeamData } from "../types";
import { formatDateTime } from "../utils";

const GIVEN_ROLES: Exclude<Role, "owner">[] = ["admin", "editor", "viewer"];

const ROLE_INFO: Record<Role, string> = {
  owner: "Everything. Created the account; can't be removed.",
  admin: "Everything, including the team, company profile and reminder settings.",
  editor: "Add, update and remove drivers, trucks and documents. Scan CDLs and cab cards.",
  viewer: "Sees everything, changes nothing. Good for drivers' managers or an auditor.",
};

function date(value: string) {
  return new Date(value).toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
}

export default function Team() {
  const { me } = useAuth();
  const can = useCan();
  const [team, setTeam] = useState<TeamData | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");
  const [note, setNote] = useState<{ ok: boolean; text: string } | null>(null);
  const [created, setCreated] = useState<InviteCreated | null>(null);
  const [copied, setCopied] = useState(false);

  const load = useCallback(
    () =>
      api<TeamData>("/team")
        .then(setTeam)
        .catch((e) => setError((e as Error).message)),
    [],
  );

  useEffect(() => {
    load();
  }, [load]);

  const act = async (key: string, fn: () => Promise<unknown>) => {
    setBusy(key);
    setNote(null);
    try {
      await fn();
    } catch (err) {
      setNote({ ok: false, text: (err as Error).message });
    } finally {
      setBusy("");
      load();
    }
  };

  const showCreated = (res: InviteCreated) => {
    setCreated(res);
    setCopied(false);
  };

  const invite = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const form = e.currentTarget;
    const data = new FormData(form);
    act("invite", async () => {
      const res = await api<InviteCreated>("/team/invites", {
        method: "POST",
        body: { email: String(data.get("email")), role: String(data.get("role")) },
      });
      showCreated(res);
      form.reset();
    });
  };

  const copy = async () => {
    if (!created) return;
    try {
      await navigator.clipboard.writeText(created.link);
      setCopied(true);
    } catch {
      setNote({ ok: false, text: "Couldn't copy. Select the link and copy it yourself." });
    }
  };

  const changeRole = (m: Member, role: Role) =>
    act(`role-${m.id}`, async () => {
      await api(`/team/members/${m.id}`, { method: "PATCH", body: { role } });
      setNote({ ok: true, text: `${m.full_name} is now ${ROLE_LABEL[role]}.` });
    });

  const remove = (m: Member) => {
    if (!window.confirm(`Remove ${m.full_name} from the team? They won't be able to sign in anymore.`)) return;
    act(`remove-${m.id}`, async () => {
      await api(`/team/members/${m.id}`, { method: "DELETE" });
      setNote({ ok: true, text: `${m.full_name} was removed.` });
    });
  };

  if (!team) {
    return (
      <>
        <PageHeader title="Team" subtitle="Invite the people who help you stay compliant." />
        {error ? <div className="form-error">{error}</div> : <p className="muted">Loading…</p>}
      </>
    );
  }

  return (
    <>
      <PageHeader title="Team" subtitle="Invite the people who help you stay compliant." />
      {error && <div className="form-error">{error}</div>}

      <div className="dash-grid team-grid">
        {can.admin ? (
          <section className="panel">
            <h2 className="panel-title">Invite someone</h2>
            <form className="form invite-form" onSubmit={invite}>
              <div className="form-row">
                <label>
                  Email
                  <input name="email" type="email" required placeholder="name@company.com" />
                </label>
                <label className="narrow-role">
                  Role
                  <select name="role" defaultValue="editor">
                    {GIVEN_ROLES.map((r) => (
                      <option key={r} value={r}>
                        {ROLE_LABEL[r]}
                      </option>
                    ))}
                  </select>
                </label>
              </div>
              <small className="help">
                {team.email_configured
                  ? "We email them a link to join. You also get the link to send another way (text, Telegram)."
                  : "Email isn't set up, so you'll get a link to send them yourself (text, Telegram, WhatsApp)."}{" "}
                The link works once, for 7 days.
              </small>

              {created && (
                <div className="invite-result">
                  <p>
                    {created.emailed
                      ? `Invite emailed to ${created.invite.email}.`
                      : created.email_error
                        ? `Couldn't email the invite (${created.email_error}). Send this link to ${created.invite.email} yourself:`
                        : `Send this link to ${created.invite.email}:`}
                  </p>
                  <div className="copy-row">
                    <input value={created.link} readOnly onFocus={(e) => e.target.select()} />
                    <button type="button" className="btn btn-ghost" onClick={copy}>
                      {copied ? "Copied" : "Copy link"}
                    </button>
                  </div>
                </div>
              )}

              <div className="form-actions">
                <button className="btn btn-primary" disabled={busy !== ""}>
                  {busy === "invite" ? "Inviting…" : "Send invite"}
                </button>
              </div>
            </form>
          </section>
        ) : (
          <section className="panel">
            <h2 className="panel-title">Your access</h2>
            <p>
              You're <strong>{ROLE_LABEL[can.role]}</strong>. {ROLE_INFO[can.role]}
            </p>
            <p className="muted">To change your role or invite someone, ask an admin or the account owner.</p>
          </section>
        )}

        <section className="panel">
          <h2 className="panel-title">Who can do what</h2>
          <dl className="role-list">
            {(["owner", ...GIVEN_ROLES] as Role[]).map((r) => (
              <div key={r}>
                <dt>
                  <span className={`role-tag role-${r}`}>{ROLE_LABEL[r]}</span>
                </dt>
                <dd>{ROLE_INFO[r]}</dd>
              </div>
            ))}
          </dl>
        </section>
      </div>

      {note && (
        <div className={`scan-note ${note.ok ? "scan-ok" : "scan-error"} team-note`} role="status">
          <p>{note.text}</p>
        </div>
      )}

      <h2 className="panel-title plain history-title">Members ({team.members.length})</h2>
      <div className="table-wrap">
        <table className="table">
          <thead>
            <tr>
              <th>Name</th>
              <th>Email</th>
              <th>Role</th>
              <th>Last sign-in</th>
              <th>Joined</th>
              {can.admin && <th />}
            </tr>
          </thead>
          <tbody>
            {team.members.map((m) => {
              const editable = can.admin && m.role !== "owner" && m.id !== me?.user.id;
              return (
                <tr key={m.id}>
                  <td>
                    <strong>{m.full_name}</strong>
                    {m.id === me?.user.id && <span className="you">you</span>}
                  </td>
                  <td>{m.email}</td>
                  <td>
                    {editable ? (
                      <select
                        className="role-select"
                        value={m.role}
                        onChange={(e) => changeRole(m, e.target.value as Role)}
                        disabled={busy !== ""}
                        aria-label={`Role of ${m.full_name}`}
                      >
                        {GIVEN_ROLES.map((r) => (
                          <option key={r} value={r}>
                            {ROLE_LABEL[r]}
                          </option>
                        ))}
                      </select>
                    ) : (
                      <span className={`role-tag role-${m.role}`}>{ROLE_LABEL[m.role]}</span>
                    )}
                  </td>
                  <td className="nowrap muted">{m.last_login_at ? formatDateTime(m.last_login_at) : "Never"}</td>
                  <td className="nowrap muted">{date(m.created_at)}</td>
                  {can.admin && (
                    <td className="right">
                      {editable && (
                        <button
                          className="btn btn-small btn-danger-ghost"
                          onClick={() => remove(m)}
                          disabled={busy !== ""}
                        >
                          {busy === `remove-${m.id}` ? "Removing…" : "Remove"}
                        </button>
                      )}
                    </td>
                  )}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {can.admin && team.invites.length > 0 && (
        <>
          <h2 className="panel-title plain history-title invites-title">Pending invites</h2>
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Email</th>
                  <th>Role</th>
                  <th>Invited by</th>
                  <th>Link expires</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {team.invites.map((i) => {
                  const expired = new Date(i.expires_at).getTime() < Date.now();
                  return (
                    <tr key={i.id}>
                      <td>
                        <strong>{i.email}</strong>
                      </td>
                      <td>
                        <span className={`role-tag role-${i.role}`}>{ROLE_LABEL[i.role]}</span>
                      </td>
                      <td>{i.invited_by_name}</td>
                      <td className={`nowrap ${expired ? "text-danger" : "muted"}`}>
                        {expired ? "Expired" : formatDateTime(i.expires_at)}
                      </td>
                      <td className="right nowrap">
                        <button
                          className="btn btn-small btn-ghost"
                          disabled={busy !== ""}
                          onClick={() =>
                            act(`resend-${i.id}`, async () => {
                              showCreated(await api<InviteCreated>(`/team/invites/${i.id}/resend`, { method: "POST" }));
                              window.scrollTo({ top: 0, behavior: "smooth" });
                            })
                          }
                        >
                          {busy === `resend-${i.id}` ? "Sending…" : "New link"}
                        </button>{" "}
                        <button
                          className="btn btn-small btn-danger-ghost"
                          disabled={busy !== ""}
                          onClick={() =>
                            act(`cancel-${i.id}`, async () => {
                              await api(`/team/invites/${i.id}`, { method: "DELETE" });
                              if (created?.invite.id === i.id) setCreated(null);
                            })
                          }
                        >
                          Cancel
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </>
      )}
    </>
  );
}
