export const ALERT_WINDOW_DAYS = 30;
/** Parse "YYYY-MM-DD" as a local date (avoids timezone shifting the day). */
function parseDate(value) {
    const [y, m, d] = value.slice(0, 10).split("-").map(Number);
    return new Date(y, m - 1, d);
}
export function formatDate(value) {
    if (!value)
        return "—";
    return parseDate(value).toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
}
export function formatDateTime(value) {
    return new Date(value).toLocaleString(undefined, {
        month: "short",
        day: "numeric",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit",
    });
}
export function daysUntil(value) {
    const today = new Date();
    today.setHours(0, 0, 0, 0);
    return Math.round((parseDate(value).getTime() - today.getTime()) / 86_400_000);
}
export function expiryState(value) {
    if (!value)
        return "none";
    const days = daysUntil(value);
    if (days < 0)
        return "expired";
    if (days <= ALERT_WINDOW_DAYS)
        return "soon";
    return "ok";
}
export function daysLabel(days) {
    if (days === 0)
        return "today";
    if (days < 0)
        return `${-days} day${days === -1 ? "" : "s"} ago`;
    return `in ${days} day${days === 1 ? "" : "s"}`;
}
export function formatSize(bytes) {
    if (bytes < 1024)
        return `${bytes} B`;
    if (bytes < 1024 * 1024)
        return `${(bytes / 1024).toFixed(0)} KB`;
    return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}
/** Turn a <form> into a plain object of strings. Empty fields become "". */
export function formValues(form) {
    const out = {};
    new FormData(form).forEach((v, k) => {
        if (typeof v === "string")
            out[k] = v.trim();
    });
    return out;
}
