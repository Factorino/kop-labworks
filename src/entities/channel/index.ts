import type { ApiClient } from "@/shared/api";

export type ChannelType = "telegram" | "vk";
export const channelName: Record<ChannelType, string> = { telegram: "Telegram", vk: "ВКонтакте" };

export interface Channel {
    id: string;
    type: ChannelType;
    title: string;
    destination: string;
    is_active: boolean;
    created_at: string;
}

export function listChannels(api: ApiClient, signal: AbortSignal) {
    return api<{ channels: Channel[] }>("/admin/channels", { signal });
}

function credentials(type: ChannelType, token: string) {
    return type === "telegram" ? { bot_token: token } : { access_token: token };
}

export function createChannel(
    api: ApiClient,
    type: ChannelType,
    destination: string,
    title: string,
    token: string,
) {
    return api<{ channel: Channel }>("/admin/channels", {
        method: "POST",
        body: { type, destination, title: title || null, credentials: credentials(type, token) },
    });
}

export function updateChannel(
    api: ApiClient,
    channel: Channel,
    title: string,
    active: boolean,
    token: string,
) {
    return api<{ channel: Channel }>(`/admin/channels/${encodeURIComponent(channel.id)}`, {
        method: "PATCH",
        body: {
            title,
            is_active: active,
            ...(token ? { credentials: credentials(channel.type, token) } : {}),
        },
    });
}

export function deleteChannel(api: ApiClient, id: string) {
    return api<void>(`/admin/channels/${encodeURIComponent(id)}`, { method: "DELETE" });
}
