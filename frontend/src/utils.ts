export const ALERT_WINDOW_DAYS = 30;

/** Parse "YYYY-MM-DD" as a local date (avoids timezone shifting the day). */
function parseDate(value: string): Date {
  const [y, m, d] = value.slice(0, 10).split("-").map(Number);
  return new Date(y, m - 1, d);
}

export function formatDate(value: string | null | undefined): string {
  if (!value) return "—";
  return parseDate(value).toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
}

/** "YYYY-MM-DD" one year later (Feb 29 becomes Feb 28), like the server's reminders. */
export function aYearAfter(value: string): string {
  const [y, m, d] = value.slice(0, 10).split("-").map(Number);
  const day = m === 2 && d === 29 ? 28 : d;
  return `${y + 1}-${String(m).padStart(2, "0")}-${String(day).padStart(2, "0")}`;
}

export function formatDateTime(value: string): string {
  return new Date(value).toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function daysUntil(value: string): number {
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  return Math.round((parseDate(value).getTime() - today.getTime()) / 86_400_000);
}

export type ExpiryState = "none" | "ok" | "soon" | "expired";

export function expiryState(value: string | null | undefined): ExpiryState {
  if (!value) return "none";
  const days = daysUntil(value);
  if (days < 0) return "expired";
  if (days <= ALERT_WINDOW_DAYS) return "soon";
  return "ok";
}

export function daysLabel(days: number): string {
  if (days === 0) return "today";
  if (days < 0) return `${-days} day${days === -1 ? "" : "s"} ago`;
  return `in ${days} day${days === 1 ? "" : "s"}`;
}

export function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

/** Turn a <form> into a plain object of strings. Empty fields become "". */
export function formValues(form: HTMLFormElement): Record<string, string> {
  const out: Record<string, string> = {};
  new FormData(form).forEach((v, k) => {
    if (typeof v === "string") out[k] = v.trim();
  });
  return out;
}

/**
 * Put scanned values into a form's inputs (by name) and briefly highlight them.
 * Empty values are skipped so nothing the user typed is erased. Returns how many were filled.
 */
export function fillInputs(form: HTMLFormElement | null, values: Record<string, string | number | null | undefined>): number {
  if (!form) return 0;
  let count = 0;
  for (const [name, value] of Object.entries(values)) {
    const input = form.elements.namedItem(name) as HTMLInputElement | null;
    if (!input || value === null || value === undefined || value === "") continue;
    input.value = String(value);
    input.classList.remove("autofilled");
    void input.offsetWidth; // restart the highlight animation
    input.classList.add("autofilled");
    count++;
  }
  return count;
}
