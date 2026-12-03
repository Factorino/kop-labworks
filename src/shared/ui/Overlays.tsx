import { useCallback, useId, useLayoutEffect, useRef, useState } from "react";
import type { ReactNode, RefObject } from "react";

import { Tooltip } from "./IconButton";

interface AnchorProps {
    anchor?: RefObject<HTMLElement | null>;
}

export function Dialog({
    title,
    onClose,
    children,
    anchor,
    busy = false,
    className = "",
}: AnchorProps & {
    title: string;
    onClose: () => void;
    children: ReactNode;
    busy?: boolean;
    className?: string;
}) {
    const ref = useRef<HTMLDialogElement>(null);
    const headingId = useId();

    useLayoutEffect(() => {
        const element = ref.current;
        if (!element) return;

        function place() {
            const rect = anchor?.current?.getBoundingClientRect();
            if (rect && element) {
                element.style.setProperty("--dialog-right", `${window.innerWidth - rect.right}px`);
                element.style.setProperty("--dialog-top", `${rect.bottom + 8}px`);
            }
        }

        place();
        element.showModal();
        window.addEventListener("resize", place);
        return () => {
            window.removeEventListener("resize", place);
            element.close();
        };
    }, [anchor]);

    return (
        <dialog
            ref={ref}
            className={`dialog${anchor ? " dialog--anchored" : ""}${className ? ` ${className}` : ""}`}
            aria-labelledby={headingId}
            onCancel={(event) => {
                if (event.target !== event.currentTarget) return;
                event.preventDefault();
                if (!busy) onClose();
            }}
            onClick={(event) => {
                if (event.target === event.currentTarget && !busy) onClose();
            }}
        >
            <div className="dialog-content stack">
                <h2 id={headingId}>{title}</h2>
                {children}
            </div>
        </dialog>
    );
}

export function Popover({
    label,
    trigger,
    children,
    tooltip,
    className = "",
    compact = false,
}: {
    label: string;
    trigger: ReactNode;
    children: (close: () => void) => ReactNode;
    tooltip?: string;
    className?: string;
    compact?: boolean;
}) {
    const id = useId();
    const button = useRef<HTMLButtonElement>(null);
    const panel = useRef<HTMLDivElement>(null);
    const [open, setOpen] = useState(false);

    const place = useCallback(() => {
        const box = panel.current;
        const rect = button.current?.getBoundingClientRect();
        if (!box || !rect) return;
        const maxLeft = window.innerWidth - box.offsetWidth - 12;
        const anchorLeft = compact ? rect.right - box.offsetWidth : rect.left;
        const left = Math.max(12, Math.min(anchorLeft, maxLeft));
        const top =
            rect.bottom + 8 + box.offsetHeight <= window.innerHeight - 12
                ? rect.bottom + 8
                : Math.max(12, rect.top - box.offsetHeight - 8);
        box.style.setProperty("--popover-left", `${left}px`);
        box.style.setProperty("--popover-top", `${top}px`);
        box.dataset.positioned = "";
    }, [compact]);

    useLayoutEffect(() => {
        const element = panel.current;
        if (!element) return;
        const syncOpen = () => {
            const visible = element.matches(":popover-open");
            if (visible) place();
            else delete element.dataset.positioned;
            setOpen(visible);
        };
        element.addEventListener("toggle", syncOpen);
        return () => element.removeEventListener("toggle", syncOpen);
    }, [place]);

    useLayoutEffect(() => {
        if (!open) return;
        place();
        window.addEventListener("resize", place);
        window.addEventListener("scroll", place, true);
        const sizes = new ResizeObserver(place);
        if (panel.current) sizes.observe(panel.current);
        if (button.current) sizes.observe(button.current);
        return () => {
            sizes.disconnect();
            window.removeEventListener("resize", place);
            window.removeEventListener("scroll", place, true);
        };
    }, [open, place]);

    const control = (
        <button
            type="button"
            ref={button}
            className={`button button--quiet ${className}`}
            aria-label={label}
            aria-expanded={open}
            aria-controls={id}
            popoverTarget={id}
        >
            {trigger}
        </button>
    );

    return (
        <>
            {tooltip ? <Tooltip label={tooltip}>{control}</Tooltip> : control}
            <div
                ref={panel}
                id={id}
                popover="auto"
                role="group"
                aria-label={label}
                className={`popover stack${compact ? " popover--compact" : ""}`}
            >
                {children(() => panel.current?.hidePopover())}
            </div>
        </>
    );
}
