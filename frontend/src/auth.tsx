import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from "react";
import { api, LOGOUT_EVENT, token } from "./api";
import type { Company, Me, Role } from "./types";

interface AuthState {
  me: Me | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (data: Record<string, string>) => Promise<void>;
  acceptInvite: (data: { token: string; full_name: string; password: string }) => Promise<void>;
  logout: () => void;
  setCompany: (company: Company) => void;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<Me | null>(null);
  const [loading, setLoading] = useState(Boolean(token.get()));

  useEffect(() => {
    if (!token.get()) return;
    api<Me>("/auth/me")
      .then(setMe)
      .catch(() => token.clear())
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    const onLogout = () => setMe(null);
    window.addEventListener(LOGOUT_EVENT, onLogout);
    return () => window.removeEventListener(LOGOUT_EVENT, onLogout);
  }, []);

  const finish = (res: Me & { access_token: string }) => {
    token.set(res.access_token);
    setMe({ user: res.user, company: res.company });
  };

  const login = useCallback(async (email: string, password: string) => {
    finish(await api("/auth/login", { method: "POST", body: { email, password } }));
  }, []);

  const register = useCallback(async (data: Record<string, string>) => {
    finish(await api("/auth/register", { method: "POST", body: data }));
  }, []);

  const acceptInvite = useCallback(async (data: { token: string; full_name: string; password: string }) => {
    finish(await api("/auth/accept-invite", { method: "POST", body: data }));
  }, []);

  const logout = useCallback(() => {
    token.clear();
    setMe(null);
  }, []);

  const setCompany = useCallback((company: Company) => {
    setMe((cur) => (cur ? { ...cur, company } : cur));
  }, []);

  return (
    <AuthContext.Provider value={{ me, loading, login, register, acceptInvite, logout, setCompany }}>{children}</AuthContext.Provider>
  );
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}

const RANK: Record<Role, number> = { viewer: 0, editor: 1, admin: 2, owner: 3 };

export const ROLE_LABEL: Record<Role, string> = { owner: "Owner", admin: "Admin", editor: "Editor", viewer: "Viewer" };

/** What the signed-in user may do. The backend checks the same rules. */
export function useCan() {
  const role = useAuth().me?.user.role ?? "viewer";
  return { edit: RANK[role] >= RANK.editor, admin: RANK[role] >= RANK.admin, role };
}
