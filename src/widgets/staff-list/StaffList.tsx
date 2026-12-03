import { Ellipsis, KeyRound, Pencil, UserRound } from "lucide-react";

import { displayRole, userStatusLabel, type User } from "@/entities/user";
import { Button, EmptyState, IconButton, Popover } from "@/shared/ui";

import "./staff-list.css";

export type StaffAction = "edit" | "password" | "revoke" | "delete";

export function StaffList({
    users,
    currentId,
    onAction,
}: {
    users: User[];
    currentId: string;
    onAction: (user: User, action: StaffAction) => void;
}) {
    if (!users.length) return <EmptyState>Сотрудники не найдены</EmptyState>;

    return (
        <ul className="panel record-list">
            {users.map((user) => (
                <li className="channel-row" key={user.id}>
                    <span className="record-icon">
                        <UserRound size={16} aria-hidden />
                    </span>
                    <div className="record-copy">
                        <strong>{user.username}</strong>
                        <p className="muted">
                            {displayRole(user.role)}
                            {user.id === currentId ? " · вы" : ""}
                        </p>
                    </div>
                    <span
                        className={`badge badge--${user.status === "active" ? "positive" : "neutral"}`}
                    >
                        {userStatusLabel[user.status]}
                    </span>
                    {user.id !== currentId && (
                        <div className="staff-actions">
                            <IconButton
                                label="Изменить сотрудника"
                                aria-haspopup="dialog"
                                onClick={() => onAction(user, "edit")}
                            >
                                <Pencil size={18} aria-hidden />
                            </IconButton>
                            <IconButton
                                label="Сбросить пароль сотрудника"
                                aria-haspopup="dialog"
                                onClick={() => onAction(user, "password")}
                            >
                                <KeyRound size={18} aria-hidden />
                            </IconButton>
                            <Popover
                                label="Другие действия с сотрудником"
                                tooltip="Другие действия"
                                className="icon-button"
                                compact
                                trigger={<Ellipsis size={18} aria-hidden />}
                            >
                                {(close) => (
                                    <div className="staff-menu">
                                        <Button
                                            onClick={() => {
                                                close();
                                                onAction(user, "revoke");
                                            }}
                                        >
                                            Завершить сессии
                                        </Button>
                                        <Button
                                            variant="danger"
                                            onClick={() => {
                                                close();
                                                onAction(user, "delete");
                                            }}
                                        >
                                            Удалить сотрудника
                                        </Button>
                                    </div>
                                )}
                            </Popover>
                        </div>
                    )}
                </li>
            ))}
        </ul>
    );
}
