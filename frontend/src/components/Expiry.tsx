import { daysLabel, daysUntil, expiryState, formatDate } from "../utils";

/** A date with a colored mark: green = fine, orange = due soon, red = expired. */
export default function Expiry({ date }: { date: string | null }) {
  const state = expiryState(date);
  if (state === "none") return <span className="muted">—</span>;
  const title = daysLabel(daysUntil(date!));
  return (
    <span className={`expiry expiry-${state}`} title={title}>
      {formatDate(date)}
    </span>
  );
}
