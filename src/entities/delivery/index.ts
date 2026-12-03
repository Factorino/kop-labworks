import type { ApiClient } from "@/shared/api";

export type SyncState = "synced" | "pending" | "queued" | "in_flight" | "failed" | "needs_review";

export interface Delivery {
    target_id: string;
    channel: { id: string; type: string; title: string; is_active: boolean };
    selected: boolean;
    desired: "present" | "absent";
    sync_state: SyncState;
    is_published: boolean;
    external_url: string | null;
    attempts: number;
    next_retry_at: string | null;
    last_error: string | null;
}

export function getDelivery(api: ApiClient, postId: string, signal: AbortSignal) {
    return api<{ deliveries: Delivery[] }>(`/admin/posts/${encodeURIComponent(postId)}/delivery`, {
        signal,
    });
}

export function setPostChannels(api: ApiClient, postId: string, channelIds: string[]) {
    return api<{ channel_ids: string[] }>(`/admin/posts/${encodeURIComponent(postId)}/channels`, {
        method: "PUT",
        body: { channel_ids: channelIds },
    });
}

export function retryDelivery(api: ApiClient, targetId: string) {
    return api<{ sync_state: SyncState }>(
        `/admin/deliveries/${encodeURIComponent(targetId)}/retry`,
        {
            method: "POST",
        },
    );
}

export function channelDeliveryLabel(
    delivery: Delivery,
    postStatus: "draft" | "published" | "unpublished",
) {
    const removing = delivery.desired === "absent" && delivery.is_published;
    switch (delivery.sync_state) {
        case "synced":
            if (delivery.is_published) return "Доставлено";
            if (delivery.selected && postStatus === "draft") return "Выбран для публикации";
            return "Внешней копии нет";
        case "pending":
            return removing ? "Ожидает удаления" : "Ожидает";
        case "queued":
            return removing ? "Удаление в очереди" : "В очереди";
        case "in_flight":
            return removing ? "Удаляется" : "Отправляется";
        case "failed":
            return "Ожидает повтора";
        case "needs_review":
            return "Требует внимания";
    }
}

export function deliveryTone(delivery: Delivery) {
    if (delivery.sync_state === "failed" || delivery.sync_state === "needs_review")
        return "warning";
    if (delivery.sync_state === "synced" && delivery.is_published) return "positive";
    return "neutral";
}
