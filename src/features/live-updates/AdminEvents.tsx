import { createContext, useContext, useEffect, useState } from "react";
import type { ReactNode } from "react";

import { API_BASE } from "@/shared/api";

type Change = "post.changed" | "delivery.changed";
type Listener = (change: Change | null, postId?: string) => void;

const Listeners = createContext<Set<Listener> | null>(null);

export function AdminEvents({
    children,
    enabled = true,
}: {
    children: ReactNode;
    enabled?: boolean;
}) {
    const [listeners] = useState(() => new Set<Listener>());

    useEffect(() => {
        if (!enabled) return;
        const stream = new EventSource(`${API_BASE}/admin/events`);
        function onOpen() {
            for (const listener of listeners) listener(null);
        }
        function onChange(event: MessageEvent<string>) {
            try {
                const { post_id } = JSON.parse(event.data) as { post_id?: string };
                if (typeof post_id === "string") {
                    for (const listener of listeners) listener(event.type as Change, post_id);
                }
            } catch {
                onOpen();
            }
        }
        stream.addEventListener("open", onOpen);
        stream.addEventListener("post.changed", onChange);
        stream.addEventListener("delivery.changed", onChange);
        return () => stream.close();
    }, [enabled, listeners]);

    return <Listeners.Provider value={listeners}>{children}</Listeners.Provider>;
}

export function useLiveRefresh(change: Change, refresh: () => void, postId?: string) {
    const listeners = useContext(Listeners);
    useEffect(() => {
        if (!listeners) return;
        const listener: Listener = (type, id) => {
            if (type === null || (type === change && (postId === undefined || postId === id))) {
                refresh();
            }
        };
        listeners.add(listener);
        return () => {
            listeners.delete(listener);
        };
    }, [change, listeners, postId, refresh]);
}
