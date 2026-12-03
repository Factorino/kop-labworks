import { useState } from "react";

import {
    createUser,
    roleLabel,
    updateUser,
    userStatusLabel,
    type User,
    type UserRole,
    type UserStatus,
} from "@/entities/user";
import type { ApiClient } from "@/shared/api";
import { useAction } from "@/shared/lib";
import { Button, Dialog, ErrorMessage, Field, Select } from "@/shared/ui";

export function StaffForm({
    user,
    api,
    onClose,
    onSaved,
}: {
    user: User | undefined;
    api: ApiClient;
    onClose: () => void;
    onSaved: (notice: string) => void;
}) {
    const [username, setUsername] = useState("");
    const [password, setPassword] = useState("");
    const [role, setRole] = useState<UserRole | "">(
        user ? (user.role === "admin" || user.role === "moderator" ? user.role : "") : "moderator",
    );
    const [status, setStatus] = useState<UserStatus>(user?.status ?? "active");
    const action = useAction();

    return (
        <Dialog
            title={user ? `Настройки сотрудника ${user.username}` : "Новый сотрудник"}
            onClose={onClose}
            busy={action.busy}
        >
            <form
                className="stack"
                onSubmit={(event) => {
                    event.preventDefault();
                    void action.run(async () => {
                        if (user) {
                            await updateUser(api, user.id, role || undefined, status);
                            onSaved("Данные сотрудника сохранены");
                        } else if (role) {
                            await createUser(api, username.trim(), password, role);
                            onSaved("Учётная запись создана");
                        }
                    });
                }}
            >
                <fieldset disabled={action.busy} className="stack">
                    {!user && (
                        <Field label="Логин">
                            <input
                                required
                                minLength={3}
                                maxLength={50}
                                autoComplete="off"
                                autoFocus
                                value={username}
                                onChange={(event) => setUsername(event.target.value)}
                            />
                        </Field>
                    )}
                    <Field label="Роль">
                        <Select
                            autoFocus={Boolean(user)}
                            value={role}
                            onChange={(event) => setRole(event.target.value as UserRole | "")}
                        >
                            {user && role === "" && <option value="">Текущая роль</option>}
                            <option value="moderator">{roleLabel.moderator}</option>
                            <option value="admin">{roleLabel.admin}</option>
                        </Select>
                    </Field>
                    {user ? (
                        <Field label="Статус">
                            <Select
                                value={status}
                                onChange={(event) => setStatus(event.target.value as UserStatus)}
                            >
                                <option value="active">{userStatusLabel.active}</option>
                                <option value="blocked">{userStatusLabel.blocked}</option>
                            </Select>
                        </Field>
                    ) : (
                        <Field label="Пароль">
                            <input
                                type="password"
                                required
                                minLength={12}
                                maxLength={128}
                                autoComplete="new-password"
                                value={password}
                                onChange={(event) => setPassword(event.target.value)}
                            />
                        </Field>
                    )}
                    <div className="actions">
                        <Button variant="primary" type="submit">
                            {user ? "Сохранить" : "Создать"}
                        </Button>
                        <Button onClick={onClose}>Отмена</Button>
                    </div>
                </fieldset>
                <ErrorMessage error={action.error} />
            </form>
        </Dialog>
    );
}
