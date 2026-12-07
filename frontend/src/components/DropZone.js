import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
import { useEffect, useRef, useState } from "react";
import { FileIcon } from "./Icons";
export const ACCEPTED_TYPES = ["application/pdf", "image/jpeg", "image/png"];
export const ACCEPT_ATTR = ".pdf,.jpg,.jpeg,.png";
export const MAX_FILE_MB = 10;
/** Split files into the ones we accept and readable reasons for the rest. */
export function checkFiles(files) {
    const ok = [];
    const errors = [];
    for (const f of files) {
        if (!ACCEPTED_TYPES.includes(f.type))
            errors.push(`${f.name}: only PDF, JPG and PNG files are allowed.`);
        else if (f.size > MAX_FILE_MB * 1024 * 1024)
            errors.push(`${f.name}: larger than ${MAX_FILE_MB} MB.`);
        else
            ok.push(f);
    }
    return { ok, errors };
}
const hasFiles = (e) => Boolean(e.dataTransfer?.types.includes("Files"));
/** A box you can drop files on, or click to choose files. */
export default function DropZone({ onFiles, multiple = false, title, hint, busy = false, compact = false, icon }) {
    const [over, setOver] = useState(false);
    const depth = useRef(0); // dragenter/leave fire for child elements too
    const input = useRef(null);
    const take = (list) => {
        const files = Array.from(list ?? []);
        if (files.length)
            onFiles(multiple ? files : files.slice(0, 1));
    };
    const onDragEnter = (e) => {
        if (!hasFiles(e) || busy)
            return;
        e.preventDefault();
        depth.current += 1;
        setOver(true);
    };
    const onDragOver = (e) => {
        if (!hasFiles(e) || busy)
            return;
        e.preventDefault();
        e.dataTransfer.dropEffect = "copy";
    };
    const onDragLeave = () => {
        depth.current = Math.max(0, depth.current - 1);
        if (depth.current === 0)
            setOver(false);
    };
    const onDrop = (e) => {
        e.preventDefault();
        e.stopPropagation(); // don't also trigger a page-level drop handler
        depth.current = 0;
        setOver(false);
        if (!busy)
            take(e.dataTransfer.files);
    };
    return (_jsxs("label", { className: `dropzone ${compact ? "dropzone-compact" : ""} ${over ? "is-over" : ""} ${busy ? "is-busy" : ""}`, onDragEnter: onDragEnter, onDragOver: onDragOver, onDragLeave: onDragLeave, onDrop: onDrop, children: [_jsx("input", { ref: input, type: "file", className: "visually-hidden", accept: ACCEPT_ATTR, multiple: multiple, disabled: busy, onChange: (e) => {
                    take(e.target.files);
                    e.target.value = ""; // allow choosing the same file again
                } }), _jsx("span", { className: "dropzone-icon", children: busy ? _jsx("span", { className: "spinner" }) : (icon ?? _jsx(FileIcon, { size: 28 })) }), _jsxs("span", { className: "dropzone-text", children: [_jsx("strong", { children: title }), hint && _jsx("small", { children: hint })] })] }));
}
/**
 * Lets a whole page accept dropped files. Returns true while files are dragged over the window.
 * Listens on `document` so it runs before the global guard in main.tsx.
 */
export function usePageFileDrop(enabled, onFiles) {
    const [dragging, setDragging] = useState(false);
    const depth = useRef(0);
    const callback = useRef(onFiles);
    callback.current = onFiles;
    useEffect(() => {
        if (!enabled) {
            setDragging(false);
            depth.current = 0;
            return;
        }
        const enter = (e) => {
            if (!hasFiles(e))
                return;
            depth.current += 1;
            setDragging(true);
        };
        const over = (e) => {
            if (!hasFiles(e))
                return;
            e.preventDefault();
            if (e.dataTransfer)
                e.dataTransfer.dropEffect = "copy";
        };
        const leave = () => {
            depth.current = Math.max(0, depth.current - 1);
            if (depth.current === 0)
                setDragging(false);
        };
        const drop = (e) => {
            e.preventDefault();
            depth.current = 0;
            setDragging(false);
            const files = Array.from(e.dataTransfer?.files ?? []);
            if (files.length)
                callback.current(files);
        };
        document.addEventListener("dragenter", enter);
        document.addEventListener("dragover", over);
        document.addEventListener("dragleave", leave);
        document.addEventListener("drop", drop);
        return () => {
            document.removeEventListener("dragenter", enter);
            document.removeEventListener("dragover", over);
            document.removeEventListener("dragleave", leave);
            document.removeEventListener("drop", drop);
        };
    }, [enabled]);
    return dragging;
}
