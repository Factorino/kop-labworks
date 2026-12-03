export const API_BASE = "/api";

export class HttpError extends Error {
    constructor(
        readonly status: number,
        readonly code: string | undefined,
        readonly detail: unknown,
    ) {
        super(`HTTP ${status}`);
    }
}

interface RequestOptions {
    method?: "GET" | "POST" | "PATCH" | "PUT" | "DELETE";
    body?: unknown;
    signal?: AbortSignal;
}

export type ApiClient = <T>(path: string, options?: RequestOptions) => Promise<T>;

export function createClient(csrfToken?: string, onUnauthorized?: () => void): ApiClient {
    return async <T>(path: string, { method = "GET", body, signal }: RequestOptions = {}) => {
        const headers = new Headers({ Accept: "application/json" });
        if (csrfToken && method !== "GET") headers.set("X-CSRF-Token", csrfToken);

        let payload: BodyInit | null = null;
        if (body instanceof FormData) {
            payload = body;
        } else if (body !== undefined) {
            headers.set("Content-Type", "application/json");
            payload = JSON.stringify(body);
        }

        const response = await fetch(`${API_BASE}${path}`, {
            method,
            headers,
            body: payload,
            signal: signal ?? null,
            credentials: "same-origin",
            cache: "no-store",
        });

        if (!response.ok) {
            const error = (await response.json().catch(() => null)) as {
                code?: string;
                detail?: unknown;
            } | null;
            if (response.status === 401 && !signal?.aborted) onUnauthorized?.();
            throw new HttpError(response.status, error?.code, error?.detail);
        }

        return response.status === 204 ? (undefined as T) : ((await response.json()) as T);
    };
}

export const request = createClient();

export interface Page<T> {
    data: T[];
    meta: { page: number; total_pages: number; has_next: boolean; has_prev: boolean };
}
