import type { ReactNode } from "react";
import { ROLE_LABEL, useAuth } from "../auth";
import { Link, navigate } from "../router";
import { BellIcon, ChartIcon, ClipboardIcon, FileIcon, ListIcon, LogoutIcon, ShieldIcon, TeamIcon, TruckIcon, UserIcon } from "./Icons";

const NAV = [
  { to: "/app", label: "Dashboard", icon: ChartIcon },
  { to: "/app/drivers", label: "Drivers", icon: UserIcon },
  { to: "/app/trucks", label: "Trucks", icon: TruckIcon },
  { to: "/app/documents", label: "Documents", icon: FileIcon },
  { to: "/app/safety", label: "Safety (FMCSA)", icon: ClipboardIcon },
  { to: "/app/reminders", label: "Reminders", icon: BellIcon },
  { to: "/app/team", label: "Team", icon: TeamIcon },
  { to: "/app/activity", label: "Activity", icon: ListIcon },
];

export default function AppLayout({ path, children }: { path: string; children: ReactNode }) {
  const { me, logout } = useAuth();

  const signOut = () => {
    logout();
    navigate("/login");
  };

  return (
    <div className="app">
      <aside className="sidebar">
        <Link to="/app" className="brand brand-light">
          <ShieldIcon size={26} />
          <span>
            Fleet<b>Shield</b>
          </span>
        </Link>
        <nav className="side-nav">
          {NAV.map(({ to, label, icon: Icon }) => (
            <Link key={to} to={to} className={path === to ? "active" : ""}>
              <Icon size={20} />
              <span>{label}</span>
            </Link>
          ))}
        </nav>
        <div className="side-foot">
          <div className="company">
            <strong>{me?.company.name}</strong>
            <small>
              {me?.company.dot_number ? `DOT ${me.company.dot_number}` : me?.user.email}
            </small>
            {me && (
              <small className="side-user">
                {me.user.full_name} · {ROLE_LABEL[me.user.role]}
              </small>
            )}
          </div>
          <button type="button" className="side-logout" onClick={signOut}>
            <LogoutIcon size={18} />
            <span>Sign out</span>
          </button>
        </div>
      </aside>
      <main className="app-main">{children}</main>
    </div>
  );
}

export function PageHeader({ title, subtitle, action }: { title: string; subtitle?: string; action?: ReactNode }) {
  return (
    <header className="page-head">
      <div>
        <h1>{title}</h1>
        {subtitle && <p>{subtitle}</p>}
      </div>
      {action}
    </header>
  );
}
