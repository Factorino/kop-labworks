import { Link } from "react-router-dom";

import { editorUrl, postStatusLabel, type PostSummary } from "@/entities/post";
import { ChannelStack } from "@/features/post-channels";
import { formatDateTime } from "@/shared/lib";
import { EmptyState } from "@/shared/ui";

export function AdminPostList({ posts, filtered }: { posts: PostSummary[]; filtered: boolean }) {
    if (!posts.length)
        return (
            <EmptyState>
                {filtered
                    ? "По этим условиям записи не найдены"
                    : "Здесь появятся записи, которые вы создадите"}
            </EmptyState>
        );

    return (
        <ul className="record-list panel">
            {posts.map((post) => {
                const published = post.status === "published" && post.published_at;
                const date = published || post.updated_at;
                return (
                    <li className="record-row" key={post.id}>
                        <div className="record-copy">
                            <Link className="record-title" to={editorUrl(post.id)}>
                                {post.title}
                            </Link>
                            {post.excerpt && (
                                <p className="record-excerpt muted">{post.excerpt}</p>
                            )}
                        </div>
                        <span
                            className={`badge badge--${post.status === "published" ? "positive" : "neutral"}`}
                        >
                            {postStatusLabel[post.status]}
                        </span>
                        <div className="post-meta record-meta">
                            <ChannelStack
                                deliveries={post.deliveries ?? []}
                                postStatus={post.status}
                            />
                            <time dateTime={date}>
                                {published ? "" : "Изменено "}
                                {formatDateTime(date)}
                            </time>
                        </div>
                    </li>
                );
            })}
        </ul>
    );
}
