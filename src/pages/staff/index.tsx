import { Plus } from "lucide-react";
import { useCallback, useState } from "react";

import { useSession } from "@/entities/session";
import {
    deleteUser,
    revokeSessions,
    roleLabel,
    searchUsers,
    userStatusLabel,
    type User,
    type UserSearch,
} from "@/entities/user";
import { ListControls, useListQuery, type FilterGroup } from "@/features/list-controls";
import { useAction, useResource } from "@/shared/lib";
import { Button, ConfirmDialog, ErrorMessage, Loading, Pagination } from "@/shared/ui";
import { StaffForm, StaffList, StaffPasswordDialog, type StaffAction } from "@/widgets/staff-list";

const groups: readonly FilterGroup[] = [
    {
        key: "role",
        label: "Роль",
        options: Object.entries(roleLabel).map(([value, label]) => ({ value, label })),
    },
    {
        key: "status",
        label: "Статус",
        options: Object.entries(userStatusLabel).map(([value, label]) => ({ value, label })),
    },
];
const sorts = [
    { value: "username", label: "По логину" },
    { value: "role", label: "По роли" },
    { value: "created_at", label: "По дате создания" },
] as const;

type Selected = { kind: "new" } | { kind: StaffAction; user: User };

export function StaffPage() {
    const { api, session } = useSession();
    const controls = useListQuery(groups, sorts);
    const [opened, setOpened] = useState<Selected | null>(null);
    const [notice, setNotice] = useState("");
    const action = useAction();
    const { query: username, page, setPage } = controls;
    const role = (controls.filters.role ?? "") as UserSearch["role"];
    const status = (controls.filters.status ?? "") as UserSearch["status"];
    const sort = controls.sort as UserSearch["sort"];
    const load = useCallback(
        (signal: AbortSignal) => searchUsers(api, { username, role, status, sort, page }, signal),
        [api, username, role, status, sort, page],
    );
    const { data, error, pending, refresh } = useResource(load);

    function saved(message: string) {
        setOpened(null);
        setNotice(message);
        refresh();
    }

    const confirmation = opened?.kind === "revoke" || opened?.kind === "delete" ? opened : null;
    const deleting = confirmation?.kind === "delete";

    return (
        <section className="stack">
            <div className="page-heading">
                <h1>Сотрудники</h1>
                <Button
                    variant="primary"
                    aria-haspopup="dialog"
                    onClick={() => {
                        setNotice("");
                        setOpened({ kind: "new" });
                    }}
                >
                    <Plus size={16} aria-hidden />
                    Добавить сотрудника
                </Button>
            </div>
            <ListControls
                label="Поиск по логину"
                groups={groups}
                sorts={sorts}
                state={controls}
                maxLength={50}
            />
            {notice && (
                <p className="success-message" role="status">
                    {notice}
                </p>
            )}
            <ErrorMessage error={error} retry={refresh} />
            <ErrorMessage error={action.error} />
            {pending && !data && <Loading />}
            {data && (
                <>
                    <StaffList
                        users={data.page.data}
                        currentId={session?.user.id ?? ""}
                        onAction={(user, kind) => {
                            if (action.busy) return;
                            setNotice("");
                            setOpened({ kind, user });
                        }}
                    />
                    <Pagination
                        page={page}
                        total={data.page.meta.total_pages}
                        pending={pending}
                        onChange={setPage}
                    />
                </>
            )}
            {(opened?.kind === "new" || opened?.kind === "edit") && (
                <StaffForm
                    key={opened.kind === "new" ? opened.kind : opened.user.id}
                    user={opened.kind === "edit" ? opened.user : undefined}
                    api={api}
                    onClose={() => setOpened(null)}
                    onSaved={saved}
                />
            )}
            {opened?.kind === "password" && (
                <StaffPasswordDialog
                    user={opened.user}
                    api={api}
                    onClose={() => setOpened(null)}
                    onSaved={() => saved("Пароль сброшен")}
                />
            )}
            {confirmation && (
                <ConfirmDialog
                    title={
                        deleting
                            ? `Удалить сотрудника ${confirmation.user.username}?`
                            : `Завершить сессии сотрудника ${confirmation.user.username}?`
                    }
                    description={
                        deleting
                            ? "Сотрудник потеряет доступ к кабинету."
                            : "Сотрудник выйдет из аккаунта на всех устройствах."
                    }
                    action={deleting ? "Удалить сотрудника" : "Завершить сессии"}
                    danger
                    onClose={() => setOpened(null)}
                    onConfirm={() =>
                        void action.run(async () => {
                            if (deleting) {
                                await deleteUser(api, confirmation.user.id);
                                saved("Учётная запись удалена");
                            } else {
                                await revokeSessions(api, confirmation.user.id);
                                saved("Сессии завершены");
                            }
                        })
                    }
                />
            )}
        </section>
    );
}
