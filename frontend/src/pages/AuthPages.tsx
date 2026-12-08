import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { api } from "../api";
import { ROLE_LABEL, useAuth } from "../auth";
import { ShieldIcon } from "../components/Icons";
import { Link, navigate } from "../router";
import type { InviteInfo } from "../types";
import { formValues } from "../utils";

function AuthShell({ title, subtitle, children }: { title: string; subtitle: string; children: ReactNode }) {
  return (
    <div className="auth-page">
      <div className="auth-card">
        <Link to="/" className="brand">
          <ShieldIcon size={28} />
          <span>
            Fleet<b>Shield</b>
          </span>
        </Link>
        <h1>{title}</h1>
        <p className="muted">{subtitle}</p>
        {children}
      </div>
    </div>
  );
}

export function Login() {
  const { login } = useAuth();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const v = formValues(e.currentTarget);
    setBusy(true);
    setError("");
    try {
      await login(v.email, v.password);
      navigate("/app");
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  };

  return (
    <AuthShell title="Welcome back" subtitle="Sign in to see what needs your attention.">
      <form className="form" onSubmit={submit}>
        <label>
          Email
          <input name="email" type="email" autoComplete="email" required autoFocus />
        </label>
        <label>
          Password
          <input name="password" type="password" autoComplete="current-password" required />
        </label>
        {error && <div className="form-error">{error}</div>}
        <button className="btn btn-primary btn-block" disabled={busy}>
          {busy ? "Signing in…" : "Sign in"}
        </button>
      </form>
      <p className="auth-switch">
        New to FleetShield? <Link to="/register">Create an account</Link>
      </p>
    </AuthShell>
  );
}

export function Register() {
  const { register } = useAuth();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const v = formValues(e.currentTarget);
    setBusy(true);
    setError("");
    try {
      await register(v);
      navigate("/app");
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  };

  return (
    <AuthShell title="Create your account" subtitle="Set up your company in under a minute.">
      <form className="form" onSubmit={submit}>
        <label>
          Company name
          <input name="company_name" required minLength={2} autoFocus />
        </label>
        <div className="form-row">
          <label>
            USDOT number <span className="optional">optional</span>
            <input name="dot_number" inputMode="numeric" maxLength={20} />
          </label>
          <label>
            MC number <span className="optional">optional</span>
            <input name="mc_number" maxLength={20} />
          </label>
        </div>
        <label>
          Your name
          <input name="full_name" autoComplete="name" required minLength={2} />
        </label>
        <label>
          Email
          <input name="email" type="email" autoComplete="email" required />
        </label>
        <label>
          Password <span className="optional">at least 8 characters</span>
          <input name="password" type="password" autoComplete="new-password" required minLength={8} maxLength={72} />
        </label>
        {error && <div className="form-error">{error}</div>}
        <button className="btn btn-primary btn-block" disabled={busy}>
          {busy ? "Creating…" : "Create account"}
        </button>
      </form>
      <p className="auth-switch">
        Already have an account? <Link to="/login">Sign in</Link>
      </p>
    </AuthShell>
  );
}

const ROLE_HINT = {
  owner: "",
  admin: "You can manage drivers, trucks, documents, the team and settings.",
  editor: "You can add and update drivers, trucks and documents.",
  viewer: "You can see everything, but not change it.",
};

export function AcceptInvite({ token }: { token: string }) {
  const { me, acceptInvite, logout } = useAuth();
  const [info, setInfo] = useState<InviteInfo | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api<InviteInfo>(`/auth/invite/${encodeURIComponent(token)}`)
      .then(setInfo)
      .catch((e) => setError((e as Error).message));
  }, [token]);

  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const v = formValues(e.currentTarget);
    if (v.password !== v.password2) return setError("The passwords don't match.");
    setBusy(true);
    setError("");
    try {
      await acceptInvite({ token, full_name: v.full_name, password: v.password });
      navigate("/app");
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  };

  if (!info) {
    return (
      <AuthShell title="Join your team" subtitle={error ? "" : "Checking your invite…"}>
        {error && <div className="form-error">{error}</div>}
        <p className="auth-switch">
          Already have an account? <Link to="/login">Sign in</Link>
        </p>
      </AuthShell>
    );
  }

  return (
    <AuthShell
      title={`Join ${info.company_name}`}
      subtitle={`${info.invited_by_name} invited you as ${ROLE_LABEL[info.role]}. ${ROLE_HINT[info.role]}`}
    >
      {me ? (
        <>
          <div className="notice">
            You're signed in as <strong>{me.user.email}</strong>. Sign out first to accept this invite for{" "}
            <strong>{info.email}</strong>.
          </div>
          <button type="button" className="btn btn-primary btn-block" onClick={logout}>
            Sign out
          </button>
        </>
      ) : (
        <form className="form" onSubmit={submit}>
          <label>
            Email
            <input value={info.email} readOnly disabled />
          </label>
          <label>
            Your name
            <input name="full_name" autoComplete="name" required minLength={2} autoFocus />
          </label>
          <label>
            Password
            <input name="password" type="password" autoComplete="new-password" required minLength={8} />
          </label>
          <label>
            Repeat password
            <input name="password2" type="password" autoComplete="new-password" required minLength={8} />
          </label>
          {error && <div className="form-error">{error}</div>}
          <button className="btn btn-primary btn-block" disabled={busy}>
            {busy ? "Joining…" : "Join the team"}
          </button>
        </form>
      )}
    </AuthShell>
  );
}
