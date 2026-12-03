import { ChevronDown } from "lucide-react";
import { cloneElement, useEffect, useId, useRef } from "react";
import type { ComponentProps, ReactElement } from "react";

export type ButtonProps = ComponentProps<"button"> & {
    variant?: "primary" | "quiet" | "danger";
};

export function Button({
    variant = "quiet",
    className = "",
    type = "button",
    ...props
}: ButtonProps) {
    return <button type={type} className={`button button--${variant} ${className}`} {...props} />;
}

export function Field({
    label,
    children,
}: {
    label: string;
    children: ReactElement<{ id?: string }>;
}) {
    const id = useId();
    return (
        <div className="field">
            <label htmlFor={id}>{label}</label>
            {cloneElement(children, { id })}
        </div>
    );
}

export function Select(props: ComponentProps<"select">) {
    return (
        <span className="select">
            <select {...props} />
            <ChevronDown size={16} aria-hidden />
        </span>
    );
}

export function ConfirmDialog({
    title,
    description,
    action,
    onClose,
    onConfirm,
    danger = false,
}: {
    title: string;
    description: string;
    action: string;
    onClose: () => void;
    onConfirm: () => void;
    danger?: boolean;
}) {
    const dialog = useRef<HTMLDialogElement>(null);
    const descriptionId = useId();

    useEffect(() => {
        const element = dialog.current;
        element?.showModal();
        return () => element?.close();
    }, []);

    return (
        <dialog
            ref={dialog}
            className="confirm-dialog"
            onCancel={onClose}
            aria-label={title}
            aria-describedby={descriptionId}
        >
            <div className="stack">
                <h2>{title}</h2>
                <p className="muted" id={descriptionId}>
                    {description}
                </p>
                <div className="confirm-dialog__actions">
                    <Button autoFocus onClick={onClose}>
                        Отмена
                    </Button>
                    <Button
                        variant={danger ? "danger" : "primary"}
                        onClick={() => {
                            onClose();
                            onConfirm();
                        }}
                    >
                        {action}
                    </Button>
                </div>
            </div>
        </dialog>
    );
}
