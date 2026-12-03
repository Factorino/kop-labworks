import { ArrowLeft } from "lucide-react";
import { useCallback } from "react";
import { Link, useLocation, useParams } from "react-router-dom";

import { getPost } from "@/entities/post";
import { useSession } from "@/entities/session";
import { HttpError } from "@/shared/api";
import { useResource } from "@/shared/lib";
import { ErrorMessage, Loading } from "@/shared/ui";
import { PostEditor } from "@/widgets/post-editor";

export function PostEditorPage({ create = false }: { create?: boolean }) {
    const { postId } = useParams();
    const location = useLocation();
    const notice = (location.state as { notice?: string } | null)?.notice;

    return (
        <section className="stack">
            <Link to="/admin/posts" className="back-link">
                <ArrowLeft size={16} aria-hidden />
                <span>К списку записей</span>
            </Link>
            <h1>{create ? "Новая запись" : "Редактор записи"}</h1>
            {create ? (
                <PostEditor key="new" initial={undefined} />
            ) : (
                <ExistingPost key={postId} id={postId ?? ""} notice={notice ?? ""} />
            )}
        </section>
    );
}

function ExistingPost({ id, notice }: { id: string; notice: string }) {
    const { api } = useSession();
    const load = useCallback((signal: AbortSignal) => getPost(api, id, signal), [api, id]);
    const { data, error, pending, refresh } = useResource(load);

    if (data) return <PostEditor initial={data.post} initialNotice={notice} />;
    if (pending) return <Loading />;
    if (error instanceof HttpError && (error.status === 404 || error.status === 422)) {
        return <p className="empty-state">Запись не найдена.</p>;
    }
    return <ErrorMessage error={error} retry={refresh} />;
}
