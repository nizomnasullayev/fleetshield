import { jsx as _jsx } from "react/jsx-runtime";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import { AuthProvider } from "./auth";
import "./styles.css";
// If a file is dropped somewhere that doesn't accept files, the browser would open it
// and leave the app (losing any half-filled form). Block that everywhere.
window.addEventListener("dragover", (e) => {
    if (e.defaultPrevented)
        return; // a drop zone already accepted it
    e.preventDefault();
    if (e.dataTransfer)
        e.dataTransfer.dropEffect = "none";
});
window.addEventListener("drop", (e) => e.preventDefault());
createRoot(document.getElementById("root")).render(_jsx(StrictMode, { children: _jsx(AuthProvider, { children: _jsx(App, {}) }) }));
