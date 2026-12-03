import { ArrowLeft } from "lucide-react";
import { useCallback } from "react";
import { Link, useParams } from "react-router-dom";

import { getPublicPost, PostContent } from "@/entities/post";
import { usePublicDeliveries } from "@/features/live-updates";
import { ChannelStack } from "@/features/post-channels";
import { useViewMode } from "@/features/view-mode";
import { HttpError } from "@/shared/api";
import { formatDate, useResource } from "@/shared/lib";
import { ErrorMessage, Loading } from "@/shared/ui";

import "./article.css";

export function BlogPostPage() {
    const { isStaff } = useViewMode();
    const { slug = "" } = useParams();
    const load = useCallback((signal: AbortSignal) => getPublicPost(slug, signal), [slug]);
    const { data, error, pending, refresh } = useResource(load);
    const delivery = usePublicDeliveries(data?.post.slug ?? "", isStaff);

    return (
        <div className="reading-column stack">
            <Link to="/" className="back-link">
                <ArrowLeft size={16} aria-hidden />
                <span>Все записи</span>
            </Link>
            {pending && !data && <Loading />}
            {error instanceof HttpError && error.status === 404 ? (
                <div className="stack">
                    <h1>Статья не найдена</h1>
                    <p className="muted">Проверьте адрес или вернитесь к списку записей.</p>
                </div>
            ) : (
                <ErrorMessage error={error} retry={refresh} />
            )}
            {data && (
                <article className="article">
                    <div className="article-heading">
                        <h1>{data.post.title}</h1>
                        <div className="post-meta">
                            <ChannelStack
                                channels={data.post.published_channels ?? []}
                                deliveries={
                                    isStaff
                                        ? delivery.data?.get(data.post.slug)?.deliveries
                                        : undefined
                                }
                            />
                            <time dateTime={data.post.published_at}>
                                {formatDate(data.post.published_at)}
                            </time>
                        </div>
                        {isStaff && (
                            <ErrorMessage error={delivery.error} retry={delivery.refresh} />
                        )}
                    </div>
                    <PostContent key={data.post.slug} content={data.post.content} />
                </article>
            )}
        </div>
    );
}
