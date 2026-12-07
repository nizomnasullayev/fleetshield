import { jsx as _jsx } from "react/jsx-runtime";
import { useEffect, useState } from "react";
// A tiny router: about 30 lines instead of a library.
const EVENT = "fs:navigate";
export function navigate(to, replace = false) {
    if (replace)
        history.replaceState(null, "", to);
    else
        history.pushState(null, "", to);
    window.dispatchEvent(new Event(EVENT));
    window.scrollTo(0, 0);
}
export function usePath() {
    const [path, setPath] = useState(location.pathname);
    useEffect(() => {
        const update = () => setPath(location.pathname);
        window.addEventListener("popstate", update);
        window.addEventListener(EVENT, update);
        return () => {
            window.removeEventListener("popstate", update);
            window.removeEventListener(EVENT, update);
        };
    }, []);
    return path;
}
export function Link({ to, onClick, ...rest }) {
    const handle = (e) => {
        onClick?.(e);
        if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey)
            return;
        e.preventDefault();
        navigate(to);
    };
    return _jsx("a", { href: to, onClick: handle, ...rest });
}
