import { createContext, useCallback, useContext, useMemo, useState } from "react";
import type { ReactNode } from "react";

import { createClient, HttpError, type ApiClient } from "@/shared/api";
import { useResource } from "@/shared/lib";
import { currentSession, type CurrentUser, type Session } from "./api";

interface SessionContextValue {
    session: Session | null;
    api: ApiClient;
    setSession: (session: Session | null) => void;
    updateSessionUser: (user: CurrentUser, csrfToken: string) => void;
    pending: boolean;
    error: unknown;
    refresh: () => void;
}

const SessionContext = createContext<SessionContextValue | null>(null);

export function SessionProvider({ children }: { children: ReactNode }) {
    const load = useCallback(async (signal: AbortSignal) => {
        try {
            return await currentSession(signal);
        } catch (error) {
            if (error instanceof HttpError && error.status === 401) return null;
            throw error;
        }
    }, []);

    const initial = useResource(load);
    const [override, setSession] = useState<Session | null>();
    const session = override === undefined ? (initial.data ?? null) : override;
    function updateSessionUser(user: CurrentUser, csrfToken: string) {
        setSession((previous) => {
            const current = previous === undefined ? initial.data : previous;
            return current?.csrf_token === csrfToken ? { ...current, user } : previous;
        });
    }

    const api = useMemo(
        () =>
            createClient(session?.csrf_token, () => {
                if (session)
                    setSession((current) =>
                        current === undefined || current === session ? null : current,
                    );
            }),
        [session],
    );

    return (
        <SessionContext.Provider
            value={{
                session,
                api,
                setSession,
                updateSessionUser,
                pending: override === undefined && initial.pending,
                error: override === undefined ? initial.error : null,
                refresh: initial.refresh,
            }}
        >
            {children}
        </SessionContext.Provider>
    );
}

export function useSession() {
    const context = useContext(SessionContext);
    if (!context) throw new Error("Missing session provider");
    return context;
}
