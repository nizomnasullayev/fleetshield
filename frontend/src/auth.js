import { jsx as _jsx } from "react/jsx-runtime";
import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api, LOGOUT_EVENT, token } from "./api";
const AuthContext = createContext(null);
export function AuthProvider({ children }) {
    const [me, setMe] = useState(null);
    const [loading, setLoading] = useState(Boolean(token.get()));
    useEffect(() => {
        if (!token.get())
            return;
        api("/auth/me")
            .then(setMe)
            .catch(() => token.clear())
            .finally(() => setLoading(false));
    }, []);
    useEffect(() => {
        const onLogout = () => setMe(null);
        window.addEventListener(LOGOUT_EVENT, onLogout);
        return () => window.removeEventListener(LOGOUT_EVENT, onLogout);
    }, []);
    const finish = (res) => {
        token.set(res.access_token);
        setMe({ user: res.user, company: res.company });
    };
    const login = useCallback(async (email, password) => {
        finish(await api("/auth/login", { method: "POST", body: { email, password } }));
    }, []);
    const register = useCallback(async (data) => {
        finish(await api("/auth/register", { method: "POST", body: data }));
    }, []);
    const logout = useCallback(() => {
        token.clear();
        setMe(null);
    }, []);
    const setCompany = useCallback((company) => {
        setMe((cur) => (cur ? { ...cur, company } : cur));
    }, []);
    return (_jsx(AuthContext.Provider, { value: { me, loading, login, register, logout, setCompany }, children: children }));
}
export function useAuth() {
    const ctx = useContext(AuthContext);
    if (!ctx)
        throw new Error("useAuth must be used inside AuthProvider");
    return ctx;
}
