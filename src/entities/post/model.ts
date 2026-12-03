import type { Delivery } from "@/entities/delivery/@x/post";

export type PostStatus = "draft" | "published" | "unpublished";
export const postStatusLabel: Record<PostStatus, string> = {
    draft: "Черновик",
    published: "Опубликована",
    unpublished: "Снята с публикации",
};

export interface TextSpan {
    text: string;
    bold?: boolean;
    italic?: boolean;
    code?: boolean;
    link?: string | null;
    underline?: boolean;
    strike?: boolean;
}

export interface PostImage {
    type: "image";
    media_id: string;
    alt?: string | null;
    caption?: string | null;
}

export type ContentBlock =
    | { type: "paragraph" | "quote"; spans: TextSpan[] }
    | { type: "heading"; text: string; level: 2 | 3 | 4 }
    | { type: "list"; items: TextSpan[][]; ordered: boolean }
    | { type: "code"; code: string; language?: string | null }
    | PostImage
    | { type: "link"; url: string; title?: string | null };

export interface PostContentData {
    blocks: ContentBlock[];
}

export interface PostSummary {
    id: string;
    title: string;
    slug: string;
    excerpt: string;
    status: PostStatus;
    updated_at: string;
    published_at: string | null;
    deliveries?: Delivery[];
}

export interface Post extends PostSummary {
    revision: number;
    content: PostContentData;
}

export interface PublicPostChannel {
    type: string;
    title: string;
    external_url?: string | null;
}

interface PublicPostHeader {
    slug: string;
    title: string;
    excerpt: string;
    published_at: string;
    published_channels?: PublicPostChannel[];
}

export interface PublicPostSummary extends PublicPostHeader {
    images?: PostImage[];
}

export interface PublicPost extends PublicPostHeader {
    content: PostContentData;
}

export interface PostDraft {
    title: string;
    slug: string;
    content: PostContentData;
}
