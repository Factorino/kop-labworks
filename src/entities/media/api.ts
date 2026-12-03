import { API_BASE, type ApiClient } from "@/shared/api";

export function mediaUrl(id: string) {
    return `${API_BASE}/public/media/${encodeURIComponent(id)}`;
}

export function uploadImage(api: ApiClient, file: File, signal: AbortSignal) {
    const body = new FormData();
    body.set("file", file);
    return api<{ media: { id: string } }>("/admin/media", { method: "POST", body, signal });
}
