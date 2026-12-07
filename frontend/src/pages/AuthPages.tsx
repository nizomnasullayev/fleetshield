import { useState, type FormEvent, type ReactNode } from "react";
import { useAuth } from "../auth";
import { ShieldIcon } from "../components/Icons";
import { Link, navigate } from "../router";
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
