import { Plus } from "lucide-react";
import { useCallback } from "react";
import { Link } from "react-router-dom";

import { postStatusLabel, searchPosts, type PostSearch } from "@/entities/post";
import { useSession } from "@/entities/session";
import { ListControls, useListQuery, type FilterGroup } from "@/features/list-controls";
import { useLiveRefresh } from "@/features/live-updates";
import { useResource } from "@/shared/lib";
import { ErrorMessage, Loading, Pagination } from "@/shared/ui";
import { AdminPostList } from "@/widgets/post-list";

const groups: readonly FilterGroup[] = [
    {
        key: "status",
        label: "Статус записи",
        options: Object.entries(postStatusLabel).map(([value, label]) => ({ value, label })),
    },
];
const sorts = [
    { value: "updated_at", label: "Сначала обновлённые" },
    { value: "created_at", label: "Сначала новые" },
    { value: "title", label: "По заголовку" },
] as const;

export function PostListPage() {
    const { api, session } = useSession();
    const controls = useListQuery(groups, sorts);
    const { query: title, page, setPage } = controls;
    const status = (controls.filters.status ?? "") as PostSearch["status"];
    const sort = controls.sort as PostSearch["sort"];
    const load = useCallback(
        (signal: AbortSignal) => searchPosts(api, { title, status, sort, page }, signal),
        [api, title, status, sort, page],
    );
    const { data, error, pending, refresh } = useResource(load);
    useLiveRefresh("post.changed", refresh);
    useLiveRefresh("delivery.changed", refresh);

    return (
        <section className="stack">
            <div className="page-heading">
                <h1>Записи</h1>
                {session?.user.permissions.includes("manage_posts") && (
                    <Link className="button button--primary" to="/admin/posts/new">
                        <Plus size={16} aria-hidden />
                        Новая запись
                    </Link>
                )}
            </div>
            <ListControls
                label="Поиск по заголовку"
                groups={groups}
                sorts={sorts}
                state={controls}
            />
            <ErrorMessage error={error} retry={refresh} />
            {pending && !data && <Loading />}
            {data && (
                <>
                    <AdminPostList posts={data.page.data} filtered={Boolean(title || status)} />
                    <Pagination
                        page={page}
                        total={data.page.meta.total_pages}
                        pending={pending}
                        onChange={setPage}
                    />
                </>
            )}
        </section>
    );
}
