import { useEffect, useRef, useState } from "react";

import { useScrollingText } from "./use-scrolling-text";
import "./copyable-value.css";

export function CopyableValue({ label, value }: { label: string; value: string }) {
    const button = useRef<HTMLButtonElement>(null);
    const feedbackTimer = useRef(0);
    const [feedback, setFeedback] = useState("");
    const { handlers, text } = useScrollingText(value);

    useEffect(() => () => clearTimeout(feedbackTimer.current), []);

    async function copy() {
        let message = "Скопировано";
        try {
            await navigator.clipboard.writeText(value);
        } catch {
            message = "Не удалось скопировать";
        }
        if (!button.current) return;
        clearTimeout(feedbackTimer.current);
        setFeedback(message);
        feedbackTimer.current = window.setTimeout(() => setFeedback(""), 2000);
    }

    return (
        <span className="copyable-value">
            <button
                type="button"
                ref={button}
                className="copyable-value__button"
                aria-label={`Скопировать ${label}. ${value}`}
                onClick={() => void copy()}
                {...handlers}
            >
                {text}
            </button>
            <span className="visually-hidden" role="status">
                {feedback}
            </span>
            {feedback && (
                <span className="copyable-value__feedback" aria-hidden="true">
                    {feedback}
                </span>
            )}
        </span>
    );
}
