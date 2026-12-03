import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import { useLocation, useNavigate } from "react-router-dom";

import { useSession } from "@/entities/session";

type Mode = "reader" | "staff";
type ReaderRoute = () => string | null;

interface ViewMode {
    isStaff: boolean;
    canSwitch: boolean;
    setMode: (mode: Mode) => void;
    registerReaderRoute: (resolve: ReaderRoute) => () => void;
}

const ViewModeContext = createContext<ViewMode | null>(null);
const storageKey = "kop-view-mode";

function savedMode(): Mode {
    try {
        return sessionStorage.getItem(storageKey) === "staff" ? "staff" : "reader";
    } catch {
        return "reader";
    }
}

function storeMode(mode: Mode) {
    try {
        sessionStorage.setItem(storageKey, mode);
    } catch {
        // The current tab still keeps the preference.
    }
}

export function ViewModeProvider({ children }: { children: ReactNode }) {
    const { session } = useSession();
    const { pathname } = useLocation();
    const navigate = useNavigate();
    const canSwitch = session?.user.permissions.includes("view_drafts") ?? false;
    const inAdmin = pathname === "/admin" || pathname.startsWith("/admin/");
    const [preference, setPreference] = useState<Mode>(savedMode);
    const readerRoute = useRef<ReaderRoute | null>(null);
    const isStaff = canSwitch && (inAdmin || preference === "staff");

    useEffect(() => {
        if (canSwitch && inAdmin) {
            storeMode("staff");
            setPreference("staff");
        }
    }, [canSwitch, inAdmin]);

    const registerReaderRoute = useCallback((resolve: ReaderRoute) => {
        readerRoute.current = resolve;
        return () => {
            if (readerRoute.current === resolve) readerRoute.current = null;
        };
    }, []);

    function setMode(mode: Mode) {
        if (!canSwitch) return;
        if (mode === "reader" && inAdmin) {
            const destination = readerRoute.current ? readerRoute.current() : "/";
            if (destination === null) return;
            navigate(destination);
        }
        storeMode(mode);
        setPreference(mode);
    }

    return (
        <ViewModeContext.Provider value={{ isStaff, canSwitch, setMode, registerReaderRoute }}>
            {children}
        </ViewModeContext.Provider>
    );
}

export function useViewMode() {
    const value = useContext(ViewModeContext);
    if (!value) throw new Error("Missing view mode provider");
    return value;
}

export function useReaderRoute(resolve: ReaderRoute) {
    const { registerReaderRoute } = useViewMode();
    useEffect(() => registerReaderRoute(resolve), [registerReaderRoute, resolve]);
}
