import { useEffect, useState } from "react";
import { api } from "../api";
import { PageHeader } from "../components/AppLayout";
import type { Activity as ActivityItem } from "../types";
import { formatDateTime } from "../utils";

export default function Activity() {
  const [items, setItems] = useState<ActivityItem[] | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api<ActivityItem[]>("/activity?limit=200")
      .then(setItems)
      .catch((e) => setError(e.message));
  }, []);

  return (
    <>
      <PageHeader title="Activity" subtitle="Every change, who made it and when. Useful for audits." />
      {error && <div className="form-error">{error}</div>}
      <div className="table-wrap">
        <table className="table">
          <thead>
            <tr>
              <th>When</th>
              <th>Who</th>
              <th>Action</th>
              <th>What happened</th>
            </tr>
          </thead>
          <tbody>
            {items === null && (
              <tr>
                <td colSpan={4} className="muted">
                  Loading…
                </td>
              </tr>
            )}
            {items?.map((a) => (
              <tr key={a.id}>
                <td className="nowrap">{formatDateTime(a.created_at)}</td>
                <td>{a.user_name}</td>
                <td>
                  <span className={`tag tag-${a.action}`}>{a.action}</span>
                </td>
                <td>{a.detail}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
