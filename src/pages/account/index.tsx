import { Check, KeyRound, LogOut, Pencil, X } from "lucide-react";
import { useLayoutEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";

import { changeUsername, signOut, useSession } from "@/entities/session";
import { displayRole, userStatusLabel } from "@/entities/user";
import { formatDateTime, useAction } from "@/shared/lib";
import { CopyableValue, ErrorMessage, IconButton } from "@/shared/ui";
import { SessionList } from "@/widgets/session-list";

import { PasswordDialog } from "./PasswordDialog";
import "./account.css";

const permissionLabels: Record<string, string> = {
    view_drafts: "Просмотр черновиков",
    manage_posts: "Управление записями",
    delete_posts: "Удаление записей",
    manage_media: "Загрузка изображений",
    manage_channels: "Управление каналами",
    manage_staff: "Управление сотрудниками",
};

export function AccountPage() {
    const { api, session, setSession, updateSessionUser } = useSession();
    const navigate = useNavigate();
    const action = useAction();
    const [editing, setEditing] = useState(false);
    const [username, setUsername] = useState("");
    const [passwordOpen, setPasswordOpen] = useState(false);
    const [sessionsVersion, setSessionsVersion] = useState(0);
    const [notice, setNotice] = useState("");
    const edit = useRef<HTMLButtonElement>(null);
    const returnFocus = useRef(false);

    useLayoutEffect(() => {
        if (!editing && returnFocus.current) {
            edit.current?.focus();
            returnFocus.current = false;
        }
    }, [editing]);

    if (!session) return null;
    const { user, csrf_token: csrfToken } = session;

    function closeEditor() {
        action.clearError();
        returnFocus.current = true;
        setEditing(false);
    }

    return (
        <section className="reading-column stack">
            <section className="panel section-panel stack" aria-label="Учётная запись">
                <div className="account-overview">
                    <div className="account-identity">
                        {editing ? (
                            <>
                                <h1 className="visually-hidden">{user.username}</h1>
                                <form
                                    className="account-name-form"
                                    onSubmit={(event) => {
                                        event.preventDefault();
                                        void action.run(async () => {
                                            const result = await changeUsername(
                                                api,
                                                username.trim(),
                                            );
                                            updateSessionUser(result.user, csrfToken);
                                            setNotice("Логин изменён");
                                            closeEditor();
                                        });
                                    }}
                                    onKeyDown={(event) => {
                                        if (event.key === "Escape" && !action.busy) {
                                            event.preventDefault();
                                            closeEditor();
                                        }
                                    }}
                                >
                                    <input
                                        aria-label="Логин"
                                        aria-describedby="username-hint"
                                        autoFocus
                                        autoComplete="username"
                                        required
                                        minLength={3}
                                        maxLength={50}
                                        pattern={"[A-Za-z0-9_\\-]+"}
                                        value={username}
                                        disabled={action.busy}
                                        onChange={(event) => setUsername(event.target.value)}
                                    />
                                    <IconButton
                                        label="Сохранить логин"
                                        type="submit"
                                        variant="primary"
                                        disabled={action.busy}
                                    >
                                        <Check size={18} aria-hidden />
                                    </IconButton>
                                    <IconButton
                                        label="Отменить редактирование"
                                        onClick={closeEditor}
                                        disabled={action.busy}
                                    >
                                        <X size={18} aria-hidden />
                                    </IconButton>
                                </form>
                            </>
                        ) : (
                            <div className="account-heading">
                                <h1>{user.username}</h1>
                                <div className="account-actions">
                                    <IconButton
                                        label="Изменить логин"
                                        ref={edit}
                                        onClick={() => {
                                            action.clearError();
                                            setNotice("");
                                            setUsername(user.username);
                                            setEditing(true);
                                        }}
                                        disabled={action.busy}
                                    >
                                        <Pencil size={18} aria-hidden />
                                    </IconButton>
                                    <IconButton
                                        label="Сменить пароль"
                                        aria-haspopup="dialog"
                                        disabled={action.busy}
                                        onClick={() => {
                                            setNotice("");
                                            setPasswordOpen(true);
                                        }}
                                    >
                                        <KeyRound size={18} aria-hidden />
                                    </IconButton>
                                    <IconButton
                                        label="Выйти из текущей сессии"
                                        disabled={action.busy}
                                        onClick={() =>
                                            void action.run(async () => {
                                                await signOut(api);
                                                setSession(null);
                                                navigate("/", { replace: true });
                                            })
                                        }
                                    >
                                        <LogOut size={18} aria-hidden />
                                    </IconButton>
                                </div>
                            </div>
                        )}
                        <div className="account-id muted">
                            <CopyableValue label="идентификатор" value={user.id} />
                        </div>
                        {editing && (
                            <p className="muted field-hint" id="username-hint">
                                От 3 до 50 символов. Латиница, цифры, дефис и подчёркивание.
                            </p>
                        )}
                    </div>
                    <dl className="account-created">
                        <dt>Дата создания</dt>
                        <dd>
                            <time dateTime={user.created_at}>
                                {formatDateTime(user.created_at)}
                            </time>
                        </dd>
                    </dl>
                </div>
                <ErrorMessage error={action.error} />
                {notice && (
                    <p className="success-message" role="status">
                        {notice}
                    </p>
                )}
                <dl className="account-facts">
                    <div>
                        <dt>Роль</dt>
                        <dd>{displayRole(user.role)}</dd>
                    </div>
                    <div>
                        <dt>Статус</dt>
                        <dd>{userStatusLabel[user.status]}</dd>
                    </div>
                </dl>
                {user.permissions.length > 0 && (
                    <details className="account-permissions">
                        <summary>Права доступа</summary>
                        <ul>
                            {user.permissions.map((permission) => (
                                <li key={permission}>
                                    {permissionLabels[permission] ?? permission}
                                </li>
                            ))}
                        </ul>
                    </details>
                )}
            </section>
            <SessionList key={sessionsVersion} />
            {passwordOpen && (
                <PasswordDialog
                    onClose={() => setPasswordOpen(false)}
                    onChanged={() => {
                        setPasswordOpen(false);
                        setNotice("Пароль изменён");
                        setSessionsVersion((version) => version + 1);
                    }}
                />
            )}
        </section>
    );
}
