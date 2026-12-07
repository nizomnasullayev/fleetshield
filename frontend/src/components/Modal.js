import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
import { useEffect } from "react";
import { CloseIcon } from "./Icons";
export default function Modal({ title, onClose, children }) {
    useEffect(() => {
        const onKey = (e) => e.key === "Escape" && onClose();
        window.addEventListener("keydown", onKey);
        document.body.style.overflow = "hidden";
        return () => {
            window.removeEventListener("keydown", onKey);
            document.body.style.overflow = "";
        };
    }, [onClose]);
    return (_jsx("div", { className: "modal-backdrop", onMouseDown: (e) => e.target === e.currentTarget && onClose(), children: _jsxs("div", { className: "modal", role: "dialog", "aria-modal": "true", "aria-label": title, children: [_jsxs("div", { className: "modal-head", children: [_jsx("h2", { children: title }), _jsx("button", { type: "button", className: "icon-btn", onClick: onClose, "aria-label": "Close", children: _jsx(CloseIcon, { size: 20 }) })] }), _jsx("div", { className: "modal-body", children: children })] }) }));
}
