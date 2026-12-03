import { useCallback, useEffect, useState } from "react";

type Loader<T> = (signal: AbortSignal) => Promise<T>;

interface Result<T> {
    load: Loader<T>;
    data: T | undefined;
    error: unknown;
    pending: boolean;
}

export function useResource<T>(load: Loader<T>) {
    const [result, setResult] = useState<Result<T>>();
    const [attempt, setAttempt] = useState(0);
    const refresh = useCallback(() => setAttempt((value) => value + 1), []);

    useEffect(() => {
        const controller = new AbortController();
        setResult((previous) => ({
            load,
            data: previous?.load === load ? previous.data : undefined,
            error: null,
            pending: true,
        }));

        void load(controller.signal).then(
            (data) => {
                if (!controller.signal.aborted) {
                    setResult({ load, data, error: null, pending: false });
                }
            },
            (error: unknown) => {
                if (!controller.signal.aborted) {
                    setResult((previous) => ({
                        load,
                        data: previous?.data,
                        error,
                        pending: false,
                    }));
                }
            },
        );

        return () => controller.abort();
    }, [load, attempt]);

    if (result?.load !== load) return { data: undefined, error: null, pending: true, refresh };
    return { data: result.data, error: result.error, pending: result.pending, refresh };
}
