import { useEffect, useState, type ReactNode } from "react";
import { api } from "../api";
import { useAuth } from "../auth";
import { PageHeader } from "../components/AppLayout";
import { FileIcon, ShieldIcon, TruckIcon, UserIcon } from "../components/Icons";
import { Link } from "../router";
import type { Activity, Alert, Dashboard as DashboardData } from "../types";
import { daysLabel, formatDate, formatDateTime } from "../utils";

const ALERT_LINK: Record<Alert["kind"], string> = {
  driver: "/app/drivers",
  truck: "/app/trucks",
  document: "/app/documents",
};

export default function Dashboard() {
  const { me } = useAuth();
  const [data, setData] = useState<DashboardData | null>(null);
  const [recent, setRecent] = useState<Activity[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([api<DashboardData>("/dashboard"), api<Activity[]>("/activity?limit=6")])
      .then(([d, a]) => {
        setData(d);
        setRecent(a);
      })
      .catch((e) => setError(e.message));
  }, []);

  const firstName = me?.user.full_name.split(" ")[0] ?? "";

  return (
    <>
      <PageHeader title={`Hello, ${firstName}`} subtitle="Here is what needs your attention today." />
      {error && <div className="form-error">{error}</div>}
      {!data && !error && <p className="muted">Loading…</p>}

      {data && (
        <>
          <div className="stats">
            <Stat label="Active drivers" value={data.drivers} icon={<UserIcon />} to="/app/drivers" />
            <Stat label="Active trucks" value={data.trucks} icon={<TruckIcon />} to="/app/trucks" />
            <Stat label="Documents" value={data.documents} icon={<FileIcon />} to="/app/documents" />
            <Stat
              label="Expired"
              value={data.expired}
              tone={data.expired ? "danger" : "ok"}
              icon={<ShieldIcon />}
            />
            <Stat
              label={`Due in ${data.window_days} days`}
              value={data.due_soon}
              tone={data.due_soon ? "warn" : "ok"}
              icon={<ShieldIcon />}
            />
          </div>

          <div className="dash-grid">
            <section className="panel">
              <h2 className="panel-title">Needs attention</h2>
              {data.alerts.length === 0 ? (
                <div className="empty">
                  <ShieldIcon size={40} />
                  <p>All clear. Nothing expires in the next {data.window_days} days.</p>
                </div>
              ) : (
                <ul className="alert-list">
                  {data.alerts.map((a) => (
                    <li key={`${a.kind}-${a.entity_id}-${a.item}`} className={`alert-item alert-${a.status}`}>
                      <div>
                        <strong>{a.name}</strong>
                        <span>
                          {a.item} {a.status === "expired" ? "expired" : "expires"} {daysLabel(a.days_left)}
                        </span>
                      </div>
                      <div className="alert-side">
                        <small>{formatDate(a.due_date)}</small>
                        <Link to={ALERT_LINK[a.kind]} className="link-arrow">
                          Open
                        </Link>
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </section>

            <section className="panel">
              <h2 className="panel-title">Recent activity</h2>
              {recent.length === 0 ? (
                <p className="muted">No activity yet.</p>
              ) : (
                <ul className="timeline">
                  {recent.map((r) => (
                    <li key={r.id}>
                      <span>{r.detail}</span>
                      <small>
                        {r.user_name} · {formatDateTime(r.created_at)}
                      </small>
                    </li>
                  ))}
                </ul>
              )}
              <Link to="/app/activity" className="link-arrow">
                See all activity
              </Link>
            </section>
          </div>

          {data.drivers === 0 && data.trucks === 0 && (
            <section className="panel getting-started">
              <h2 className="panel-title">Get started in 3 steps</h2>
              <ol>
                <li>
                  <Link to="/app/drivers">Add your drivers</Link> with their CDL and medical card dates.
                </li>
                <li>
                  <Link to="/app/trucks">Add your trucks</Link> with registration, inspection and insurance dates.
                </li>
                <li>
                  <Link to="/app/documents">Upload documents</Link> so everything is in one place.
                </li>
              </ol>
            </section>
          )}
        </>
      )}
    </>
  );
}

function Stat(props: { label: string; value: number; icon: ReactNode; tone?: "ok" | "warn" | "danger"; to?: string }) {
  const body = (
    <>
      <span className="stat-icon">{props.icon}</span>
      <span className="stat-value">{props.value}</span>
      <span className="stat-label">{props.label}</span>
    </>
  );
  const cls = `stat ${props.tone ? `stat-${props.tone}` : ""}`;
  return props.to ? (
    <Link to={props.to} className={cls}>
      {body}
    </Link>
  ) : (
    <div className={cls}>{body}</div>
  );
}
