import { useState } from "react";
import type { ReactNode } from "react";

import { Button, type ButtonProps } from "./Controls";

import "./icon-button.css";

export function IconButton({
    label,
    className = "",
    ...props
}: Omit<ButtonProps, "aria-label"> & { label: string }) {
    return (
        <Tooltip label={label}>
            <Button {...props} className={`icon-button ${className}`} aria-label={label} />
        </Tooltip>
    );
}

export function Tooltip({
    label,
    children,
    id,
}: {
    label: string;
    children: ReactNode;
    id?: string;
}) {
    const [dismissed, setDismissed] = useState(false);

    return (
        <span
            className="icon-tooltip"
            data-dismissed={dismissed ? "" : undefined}
            onPointerEnter={() => setDismissed(false)}
            onFocus={() => setDismissed(false)}
            onKeyDown={(event) => {
                if (event.key === "Escape") setDismissed(true);
            }}
        >
            {children}
            <span
                className="icon-tooltip__text"
                id={id}
                role={id ? "tooltip" : undefined}
                aria-hidden={id ? undefined : true}
            >
                {label}
            </span>
        </span>
    );
}
