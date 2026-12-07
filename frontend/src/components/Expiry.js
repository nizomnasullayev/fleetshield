import { jsx as _jsx } from "react/jsx-runtime";
import { daysLabel, daysUntil, expiryState, formatDate } from "../utils";
/** A date with a colored mark: green = fine, orange = due soon, red = expired. */
export default function Expiry({ date }) {
    const state = expiryState(date);
    if (state === "none")
        return _jsx("span", { className: "muted", children: "\u2014" });
    const title = daysLabel(daysUntil(date));
    return (_jsx("span", { className: `expiry expiry-${state}`, title: title, children: formatDate(date) }));
}
