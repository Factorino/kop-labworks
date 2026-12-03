import { useState } from "react";

import { changePassword, useSession } from "@/entities/session";
import { useAction } from "@/shared/lib";
import { Button, Dialog, ErrorMessage, Field } from "@/shared/ui";

export function PasswordDialog({
    onClose,
    onChanged,
}: {
    onClose: () => void;
    onChanged: () => void;
}) {
    const { api } = useSession();
    const [current, setCurrent] = useState("");
    const [password, setPassword] = useState("");
    const action = useAction();

    return (
        <Dialog title="Сменить пароль" onClose={onClose} busy={action.busy}>
            <form
                className="stack"
                onSubmit={(event) => {
                    event.preventDefault();
                    void action.run(async () => {
                        await changePassword(api, current, password);
                        onChanged();
                    });
                }}
            >
                <fieldset className="stack" disabled={action.busy}>
                    <Field label="Текущий пароль">
                        <input
                            type="password"
                            autoComplete="current-password"
                            autoFocus
                            required
                            value={current}
                            onChange={(event) => setCurrent(event.target.value)}
                        />
                    </Field>
                    <Field label="Новый пароль">
                        <input
                            type="password"
                            autoComplete="new-password"
                            minLength={12}
                            maxLength={128}
                            required
                            value={password}
                            onChange={(event) => setPassword(event.target.value)}
                            aria-describedby="account-password-hint"
                        />
                    </Field>
                    <p className="muted field-hint" id="account-password-hint">
                        От 12 символов, включая строчные и прописные латинские буквы и цифру.
                    </p>
                    <div className="actions">
                        <Button type="submit" variant="primary">
                            Сменить пароль
                        </Button>
                        <Button onClick={onClose}>Отмена</Button>
                    </div>
                </fieldset>
                <ErrorMessage error={action.error} />
            </form>
        </Dialog>
    );
}
