import type { User } from "@/entities/user/@x/session";
import { request, type ApiClient } from "@/shared/api";

export interface CurrentUser extends User {
    permissions: string[];
}

export interface Session {
    user: CurrentUser;
    csrf_token: string;
}

export interface SessionRecord {
    id: string;
    created_at: string;
    last_seen_at: string;
    expires_at: string;
    user_agent: string | null;
    ip_address: string | null;
    is_current: boolean;
}

export function currentSession(signal: AbortSignal) {
    return request<Session>("/auth/me", { signal });
}

export function signIn(username: string, password: string) {
    return request<Session>("/auth/login", { method: "POST", body: { username, password } });
}

export function signOut(api: ApiClient, everywhere = false) {
    return api<void>(everywhere ? "/auth/logout-everywhere" : "/auth/logout", { method: "POST" });
}

export function listSessions(api: ApiClient, signal: AbortSignal) {
    return api<{ sessions: SessionRecord[] }>("/auth/sessions", { signal });
}

export function endSession(api: ApiClient, id: string) {
    return api<void>(`/auth/sessions/${encodeURIComponent(id)}`, { method: "DELETE" });
}

export function changePassword(api: ApiClient, currentPassword: string, newPassword: string) {
    return api<void>("/auth/password", {
        method: "PUT",
        body: { current_password: currentPassword, new_password: newPassword },
    });
}

export function changeUsername(api: ApiClient, username: string) {
    return api<{ user: CurrentUser }>("/auth/me", { method: "PATCH", body: { username } });
}
