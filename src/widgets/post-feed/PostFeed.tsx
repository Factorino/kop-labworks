import { BookOpen } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";

import {
    getPublicFeed,
    PostGallery,
    publicPostUrl,
    type PublicPostSummary,
} from "@/entities/post";
import { usePublicDeliveries } from "@/features/live-updates";
import { ChannelStack } from "@/features/post-channels";
import { useViewMode } from "@/features/view-mode";
import { formatDate, useResource } from "@/shared/lib";
import { Button, ErrorMessage, Loading } from "@/shared/ui";

import "./feed.css";

export function PostFeed() {
    const { isStaff } = useViewMode();
    const { data, error, pending, refresh } = useResource(getPublicFeed);
    const [more, setMore] = useState<{ items: PublicPostSummary[]; cursor: string | null }>();
    const [nextError, setNextError] = useState<unknown>(null);
    const [loadingMore, setLoadingMore] = useState(false);
    const inFlight = useRef<AbortController | null>(null);
    const cursor = more ? more.cursor : data?.page.next_cursor;
    const posts = [...(data?.page.data ?? []), ...(more?.items ?? [])];
    const delivery = usePublicDeliveries(posts.map((post) => post.slug).join("/"), isStaff);

    useEffect(() => () => inFlight.current?.abort(), []);

    async function loadMore() {
        if (!cursor || inFlight.current) return;
        const controller = new AbortController();
        inFlight.current = controller;
        setLoadingMore(true);
        setNextError(null);

        try {
            const { page } = await getPublicFeed(controller.signal, cursor);
            setMore((previous) => ({
                items: [...(previous?.items ?? []), ...page.data],
                cursor: page.next_cursor,
            }));
        } catch (error) {
            if (!controller.signal.aborted) setNextError(error);
        } finally {
            inFlight.current = null;
            if (!controller.signal.aborted) setLoadingMore(false);
        }
    }

    return (
        <div className="stack">
            {pending && !data && <Loading />}
            <ErrorMessage error={error} retry={refresh} />
            {isStaff && <ErrorMessage error={delivery.error} retry={delivery.refresh} />}
            {data && posts.length === 0 && (
                <div className="feed-empty">
                    <BookOpen size={24} aria-hidden />
                    <p>Пока нет опубликованных записей.</p>
                </div>
            )}
            {posts.length > 0 && (
                <ol className="feed-list">
                    {posts.map((post) => (
                        <li key={post.slug}>
                            <article className="feed-card">
                                <h2>
                                    <Link to={publicPostUrl(post.slug)}>{post.title}</Link>
                                </h2>
                                {post.images?.length ? (
                                    <PostGallery images={post.images} feedPreview />
                                ) : null}
                                {post.excerpt && <p>{post.excerpt}</p>}
                                <div className="post-meta">
                                    <ChannelStack
                                        channels={post.published_channels ?? []}
                                        deliveries={
                                            isStaff
                                                ? delivery.data?.get(post.slug)?.deliveries
                                                : undefined
                                        }
                                    />
                                    <time dateTime={post.published_at}>
                                        {formatDate(post.published_at)}
                                    </time>
                                </div>
                            </article>
                        </li>
                    ))}
                </ol>
            )}
            <ErrorMessage error={nextError} />
            {cursor && (
                <Button
                    className="load-more"
                    disabled={loadingMore}
                    onClick={() => void loadMore()}
                >
                    {loadingMore ? "Загрузка…" : "Показать ещё"}
                </Button>
            )}
        </div>
    );
}
