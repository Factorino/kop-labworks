import { request, type ApiClient, type Page } from "@/shared/api";
import { containsPattern } from "@/shared/lib";
import type {
    Post,
    PostDraft,
    PostStatus,
    PostSummary,
    PublicPost,
    PublicPostSummary,
} from "./model";

export function publicPostUrl(slug: string) {
    return `/posts/${encodeURIComponent(slug)}`;
}

export function editorUrl(id: string) {
    return `/admin/posts/${encodeURIComponent(id)}`;
}

export function getPublicFeed(signal: AbortSignal, cursor: string | null = null) {
    const query = cursor ? `?cursor=${encodeURIComponent(cursor)}` : "";
    return request<{ page: { data: PublicPostSummary[]; next_cursor: string | null } }>(
        `/public/posts${query}`,
        { signal },
    );
}

export function getPublicPost(slug: string, signal: AbortSignal) {
    return request<{ post: PublicPost }>(`/public/posts/${encodeURIComponent(slug)}`, { signal });
}

export interface PostSearch {
    title: string;
    status: PostStatus | "";
    sort: "updated_at" | "created_at" | "title";
    page: number;
}

export function searchPosts(api: ApiClient, search: PostSearch, signal: AbortSignal) {
    const params = [];
    if (search.title) {
        params.push({ field: "title", operator: "ilike", value: containsPattern(search.title) });
    }
    if (search.status) params.push({ field: "status", operator: "eq", value: search.status });
    return api<{ page: Page<PostSummary> }>("/admin/posts/search", {
        method: "POST",
        body: {
            filter: { params },
            sort: {
                params: [
                    { field: search.sort, direction: search.sort === "title" ? "asc" : "desc" },
                ],
            },
            pagination: { page: search.page },
        },
        signal,
    });
}

export function getPost(api: ApiClient, id: string, signal?: AbortSignal) {
    return api<{ post: Post }>(editorUrl(id), signal ? { signal } : {});
}

interface SavedPost {
    post_id: string;
    slug: string;
    revision: number;
}

export function createPost(api: ApiClient, draft: PostDraft) {
    return api<SavedPost>("/admin/posts", {
        method: "POST",
        body: { ...draft, slug: draft.slug || null },
    });
}

export function updatePost(api: ApiClient, id: string, revision: number, draft: PostDraft) {
    return api<SavedPost>(editorUrl(id), {
        method: "PATCH",
        body: {
            title: draft.title,
            content: draft.content,
            ...(draft.slug ? { slug: draft.slug } : {}),
            revision,
        },
    });
}

export function transitionPost(
    api: ApiClient,
    id: string,
    operation: "publish" | "unpublish" | "delete",
) {
    const path = editorUrl(id);
    return api<{ status: PostStatus; revision: number }>(
        operation === "delete" ? path : `${path}/${operation}`,
        { method: operation === "delete" ? "DELETE" : "POST" },
    );
}

export async function searchVisiblePostSummaries(
    api: ApiClient,
    slugs: string[],
    signal: AbortSignal,
) {
    const summaries: PostSummary[] = [];
    const size = 100;
    for (let offset = 0; offset < slugs.length; offset += size) {
        const response = await api<{ page: Page<PostSummary> }>("/admin/posts/search", {
            method: "POST",
            body: {
                filter: {
                    params: [
                        {
                            field: "slug",
                            operator: "in",
                            value: slugs.slice(offset, offset + size),
                        },
                        { field: "status", operator: "eq", value: "published" },
                    ],
                },
                pagination: { page_size: size },
            },
            signal,
        });
        summaries.push(...response.page.data);
    }
    return new Map(summaries.map((post) => [post.slug, post]));
}
