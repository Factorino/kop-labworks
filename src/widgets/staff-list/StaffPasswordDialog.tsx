import { useState } from "react";

import { resetPassword, type User } from "@/entities/user";
import type { ApiClient } from "@/shared/api";
import { useAction } from "@/shared/lib";
import { Button, Dialog, ErrorMessage, Field } from "@/shared/ui";

export function StaffPasswordDialog({
    user,
    api,
    onClose,
    onSaved,
}: {
    user: User;
    api: ApiClient;
    onClose: () => void;
    onSaved: () => void;
}) {
    const [password, setPassword] = useState("");
    const action = useAction();

    return (
        <Dialog title={`Сброс пароля для ${user.username}`} onClose={onClose} busy={action.busy}>
            <p className="muted">После сброса сотрудник выйдет из аккаунта на всех устройствах.</p>
            <form
                className="stack"
                onSubmit={(event) => {
                    event.preventDefault();
                    void action.run(async () => {
                        await resetPassword(api, user.id, password);
                        onSaved();
                    });
                }}
            >
                <fieldset className="stack" disabled={action.busy}>
                    <Field label="Новый пароль">
                        <input
                            type="password"
                            autoComplete="new-password"
                            autoFocus
                            required
                            minLength={12}
                            maxLength={128}
                            value={password}
                            onChange={(event) => setPassword(event.target.value)}
                            aria-describedby="staff-password-hint"
                        />
                    </Field>
                    <p className="muted field-hint" id="staff-password-hint">
                        От 12 символов, включая строчные и прописные латинские буквы и цифру.
                    </p>
                    <div className="actions">
                        <Button variant="primary" type="submit">
                            Сбросить пароль
                        </Button>
                        <Button onClick={onClose}>Отмена</Button>
                    </div>
                </fieldset>
                <ErrorMessage error={action.error} />
            </form>
        </Dialog>
    );
}
