import type { ApiClient, Page } from "@/shared/api";
import { containsPattern } from "@/shared/lib";

export type UserRole = "admin" | "moderator";
export type UserStatus = "active" | "blocked";

export const roleLabel: Record<UserRole, string> = {
    admin: "Администратор",
    moderator: "Модератор",
};
export const userStatusLabel: Record<UserStatus, string> = {
    active: "Активен",
    blocked: "Заблокирован",
};

export interface User {
    id: string;
    username: string;
    role: string;
    status: UserStatus;
    created_at: string;
}

export function displayRole(role: string) {
    return role
        .split("|")
        .map((part) => (part === "admin" || part === "moderator" ? roleLabel[part] : part))
        .join(", ");
}

function userPath(id: string) {
    return `/admin/users/${encodeURIComponent(id)}`;
}

export interface UserSearch {
    username: string;
    role: UserRole | "";
    status: UserStatus | "";
    sort: "username" | "role" | "created_at";
    page: number;
}

export function searchUsers(api: ApiClient, search: UserSearch, signal: AbortSignal) {
    const params = [];
    if (search.username)
        params.push({
            field: "username",
            operator: "ilike",
            value: containsPattern(search.username),
        });
    if (search.role) params.push({ field: "role", operator: "eq", value: search.role });
    if (search.status) params.push({ field: "status", operator: "eq", value: search.status });
    return api<{ page: Page<User> }>("/admin/users/search", {
        method: "POST",
        body: {
            filter: { params },
            sort: {
                params: [
                    {
                        field: search.sort,
                        direction: search.sort === "created_at" ? "desc" : "asc",
                    },
                ],
            },
            pagination: { page: search.page },
        },
        signal,
    });
}

export function createUser(api: ApiClient, username: string, password: string, role: UserRole) {
    return api<{ user: User }>("/admin/users", {
        method: "POST",
        body: { username, password, role },
    });
}

export function updateUser(
    api: ApiClient,
    id: string,
    role: UserRole | undefined,
    status: UserStatus,
) {
    return api<{ user: User }>(userPath(id), { method: "PATCH", body: { role, status } });
}

export function resetPassword(api: ApiClient, id: string, password: string) {
    return api<void>(`${userPath(id)}/password`, {
        method: "PUT",
        body: { new_password: password },
    });
}

export function revokeSessions(api: ApiClient, id: string) {
    return api<void>(`${userPath(id)}/sessions`, { method: "DELETE" });
}

export function deleteUser(api: ApiClient, id: string) {
    return api<void>(userPath(id), { method: "DELETE" });
}
