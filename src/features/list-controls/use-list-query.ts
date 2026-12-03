import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";

export interface ListOption {
    value: string;
    label: string;
}

export interface FilterGroup {
    key: string;
    label: string;
    options: readonly ListOption[];
}

export function useListQuery(groups: readonly FilterGroup[], sorts: readonly ListOption[]) {
    const [params, setParams] = useSearchParams();
    const query = params.get("q") ?? "";
    const [text, setText] = useState(query);
    const rawPage = Number(params.get("page") ?? 1);
    const page = Number.isSafeInteger(rawPage) && rawPage > 0 && rawPage <= 100_000 ? rawPage : 1;
    const sort =
        sorts.find(({ value }) => value === params.get("sort"))?.value ?? sorts[0]?.value ?? "";
    const filters = Object.fromEntries(
        groups.map(({ key, options }) => [
            key,
            options.find(({ value }) => value === params.get(key))?.value ?? "",
        ]),
    );

    useEffect(() => setText(query), [query]);

    useEffect(() => {
        const nextQuery = text.trim();
        if (nextQuery === query) return;
        const timer = window.setTimeout(() => {
            setParams(
                (previous) => {
                    const next = new URLSearchParams(previous);
                    if (nextQuery) next.set("q", nextQuery);
                    else next.delete("q");
                    next.delete("page");
                    return next;
                },
                { replace: true },
            );
        }, 300);
        return () => window.clearTimeout(timer);
    }, [query, setParams, text]);

    function setCriterion(key: string, value: string) {
        setParams(
            (previous) => {
                const next = new URLSearchParams(previous);
                if (value) next.set(key, value);
                else next.delete(key);
                next.delete("page");
                return next;
            },
            { replace: true },
        );
    }

    function clearFilters() {
        setParams(
            (previous) => {
                const next = new URLSearchParams(previous);
                for (const { key } of groups) next.delete(key);
                next.delete("page");
                return next;
            },
            { replace: true },
        );
    }

    function setPage(value: number) {
        setParams((previous) => {
            const next = new URLSearchParams(previous);
            if (value > 1) next.set("page", String(value));
            else next.delete("page");
            return next;
        });
    }

    return { query, text, setText, page, setPage, sort, filters, setCriterion, clearFilters };
}
