import { useRef, useState } from "react";

export function useAction() {
    const locked = useRef(false);
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState<unknown>(null);

    async function run(action: () => Promise<void>) {
        if (locked.current) return;

        locked.current = true;
        setBusy(true);
        setError(null);
        try {
            await action();
        } catch (error) {
            setError(error);
        } finally {
            locked.current = false;
            setBusy(false);
        }
    }

    return { busy, error, run, clearError: () => setError(null) };
}
