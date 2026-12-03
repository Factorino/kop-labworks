import { useCallback } from "react";

import { searchVisiblePostSummaries, type PostSummary } from "@/entities/post";
import { useSession } from "@/entities/session";
import { useResource } from "@/shared/lib";

import { useLiveRefresh } from "./AdminEvents";

export function usePublicDeliveries(slugs: string, enabled: boolean) {
    const { api } = useSession();
    const load = useCallback(
        (signal: AbortSignal) =>
            enabled && slugs
                ? searchVisiblePostSummaries(api, slugs.split("/"), signal)
                : Promise.resolve(new Map<string, PostSummary>()),
        [api, enabled, slugs],
    );
    const result = useResource(load);
    useLiveRefresh("delivery.changed", result.refresh);
    useLiveRefresh("post.changed", result.refresh);
    return result;
}
