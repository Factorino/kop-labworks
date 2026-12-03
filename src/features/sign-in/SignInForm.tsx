import { useState } from "react";

import { signIn, useSession } from "@/entities/session";
import { useAction } from "@/shared/lib";
import { Button, ErrorMessage, Field } from "@/shared/ui";

export function SignInForm({
    onSuccess,
    onBusyChange,
    onCancel,
}: {
    onSuccess: () => void;
    onBusyChange: (value: boolean) => void;
    onCancel: () => void;
}) {
    const { setSession } = useSession();
    const [username, setUsername] = useState("");
    const [password, setPassword] = useState("");
    const action = useAction();

    return (
        <form
            className="stack"
            onSubmit={(event) => {
                event.preventDefault();
                void action.run(async () => {
                    onBusyChange(true);
                    try {
                        setSession(await signIn(username.trim(), password));
                        onSuccess();
                    } finally {
                        onBusyChange(false);
                    }
                });
            }}
        >
            <fieldset disabled={action.busy} className="stack">
                <Field label="Логин">
                    <input
                        autoFocus
                        autoComplete="username"
                        required
                        value={username}
                        onChange={(event) => setUsername(event.target.value)}
                    />
                </Field>
                <Field label="Пароль">
                    <input
                        type="password"
                        autoComplete="current-password"
                        required
                        value={password}
                        onChange={(event) => setPassword(event.target.value)}
                    />
                </Field>
                <div className="actions">
                    <Button type="submit" variant="primary">
                        {action.busy ? "Входим…" : "Войти"}
                    </Button>
                    <Button onClick={onCancel}>Отмена</Button>
                </div>
            </fieldset>
            <ErrorMessage error={action.error} />
        </form>
    );
}
