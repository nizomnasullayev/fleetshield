import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
import { useState } from "react";
import { useAuth } from "../auth";
import { ShieldIcon } from "../components/Icons";
import { Link, navigate } from "../router";
import { formValues } from "../utils";
function AuthShell({ title, subtitle, children }) {
    return (_jsx("div", { className: "auth-page", children: _jsxs("div", { className: "auth-card", children: [_jsxs(Link, { to: "/", className: "brand", children: [_jsx(ShieldIcon, { size: 28 }), _jsxs("span", { children: ["Fleet", _jsx("b", { children: "Shield" })] })] }), _jsx("h1", { children: title }), _jsx("p", { className: "muted", children: subtitle }), children] }) }));
}
export function Login() {
    const { login } = useAuth();
    const [error, setError] = useState("");
    const [busy, setBusy] = useState(false);
    const submit = async (e) => {
        e.preventDefault();
        const v = formValues(e.currentTarget);
        setBusy(true);
        setError("");
        try {
            await login(v.email, v.password);
            navigate("/app");
        }
        catch (err) {
            setError(err.message);
            setBusy(false);
        }
    };
    return (_jsxs(AuthShell, { title: "Welcome back", subtitle: "Sign in to see what needs your attention.", children: [_jsxs("form", { className: "form", onSubmit: submit, children: [_jsxs("label", { children: ["Email", _jsx("input", { name: "email", type: "email", autoComplete: "email", required: true, autoFocus: true })] }), _jsxs("label", { children: ["Password", _jsx("input", { name: "password", type: "password", autoComplete: "current-password", required: true })] }), error && _jsx("div", { className: "form-error", children: error }), _jsx("button", { className: "btn btn-primary btn-block", disabled: busy, children: busy ? "Signing in…" : "Sign in" })] }), _jsxs("p", { className: "auth-switch", children: ["New to FleetShield? ", _jsx(Link, { to: "/register", children: "Create an account" })] })] }));
}
export function Register() {
    const { register } = useAuth();
    const [error, setError] = useState("");
    const [busy, setBusy] = useState(false);
    const submit = async (e) => {
        e.preventDefault();
        const v = formValues(e.currentTarget);
        setBusy(true);
        setError("");
        try {
            await register(v);
            navigate("/app");
        }
        catch (err) {
            setError(err.message);
            setBusy(false);
        }
    };
    return (_jsxs(AuthShell, { title: "Create your account", subtitle: "Set up your company in under a minute.", children: [_jsxs("form", { className: "form", onSubmit: submit, children: [_jsxs("label", { children: ["Company name", _jsx("input", { name: "company_name", required: true, minLength: 2, autoFocus: true })] }), _jsxs("div", { className: "form-row", children: [_jsxs("label", { children: ["USDOT number ", _jsx("span", { className: "optional", children: "optional" }), _jsx("input", { name: "dot_number", inputMode: "numeric", maxLength: 20 })] }), _jsxs("label", { children: ["MC number ", _jsx("span", { className: "optional", children: "optional" }), _jsx("input", { name: "mc_number", maxLength: 20 })] })] }), _jsxs("label", { children: ["Your name", _jsx("input", { name: "full_name", autoComplete: "name", required: true, minLength: 2 })] }), _jsxs("label", { children: ["Email", _jsx("input", { name: "email", type: "email", autoComplete: "email", required: true })] }), _jsxs("label", { children: ["Password ", _jsx("span", { className: "optional", children: "at least 8 characters" }), _jsx("input", { name: "password", type: "password", autoComplete: "new-password", required: true, minLength: 8, maxLength: 72 })] }), error && _jsx("div", { className: "form-error", children: error }), _jsx("button", { className: "btn btn-primary btn-block", disabled: busy, children: busy ? "Creating…" : "Create account" })] }), _jsxs("p", { className: "auth-switch", children: ["Already have an account? ", _jsx(Link, { to: "/login", children: "Sign in" })] })] }));
}
