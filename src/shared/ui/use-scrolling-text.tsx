import { useLayoutEffect, useRef, useState } from "react";
import type { KeyboardEvent, PointerEvent } from "react";

import "./scrolling-text.css";

export function useScrollingText(value: string) {
    const track = useRef<HTMLSpanElement>(null);
    const content = useRef<HTMLSpanElement>(null);
    const frame = useRef(0);
    const [fade, setFade] = useState({ start: false, end: false });

    function updateFade() {
        const element = track.current;
        if (!element) return;
        const start = element.scrollLeft > 1;
        const end = element.scrollWidth - element.clientWidth - element.scrollLeft > 1;
        setFade((previous) =>
            previous.start === start && previous.end === end ? previous : { start, end },
        );
    }

    useLayoutEffect(() => {
        const element = track.current;
        const text = content.current;
        if (!element || !text) return;
        element.scrollLeft = 0;
        updateFade();
        const sizes = new ResizeObserver(updateFade);
        sizes.observe(element);
        sizes.observe(text);
        return () => {
            sizes.disconnect();
            cancelAnimationFrame(frame.current);
        };
    }, [value]);

    function onPointerEnter(event: PointerEvent) {
        const element = track.current;
        if (!element || event.pointerType === "touch") return;
        if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
        if (element.scrollLeft >= element.scrollWidth - element.clientWidth) return;

        const origin = element.scrollLeft;
        let started: number | undefined;
        const advance = (now: number) => {
            started ??= now;
            const position = origin + (now - started) * 0.1;
            element.scrollLeft = position;
            if (position < element.scrollWidth - element.clientWidth) {
                frame.current = requestAnimationFrame(advance);
            }
        };

        cancelAnimationFrame(frame.current);
        frame.current = requestAnimationFrame(advance);
    }

    function onPointerLeave(event: PointerEvent) {
        if (event.pointerType === "touch") return;
        cancelAnimationFrame(frame.current);
        if (track.current) track.current.scrollLeft = 0;
    }

    function onKeyDown(event: KeyboardEvent) {
        if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
        const element = track.current;
        if (!element || element.scrollWidth <= element.clientWidth) return;
        event.preventDefault();
        cancelAnimationFrame(frame.current);
        element.scrollBy(event.key === "ArrowRight" ? 80 : -80, 0);
    }

    return {
        handlers: { onPointerEnter, onPointerLeave, onKeyDown },
        text: (
            <span
                className="scrolling-text"
                ref={track}
                onScroll={updateFade}
                data-fade-start={fade.start ? "" : undefined}
                data-fade-end={fade.end ? "" : undefined}
            >
                <span className="scrolling-text__content" ref={content}>
                    {value}
                </span>
            </span>
        ),
    };
}
