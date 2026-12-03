import { useCallback, useId, useState } from "react";
import { useNavigate } from "react-router-dom";

import {
    endSession,
    listSessions,
    signOut,
    useSession,
    type SessionRecord,
} from "@/entities/session";
import { useAction, useResource } from "@/shared/lib";
import { Button, ConfirmDialog, EmptyState, ErrorMessage, Loading, Tooltip } from "@/shared/ui";

import { describeSessionClient } from "./session-display";
import { SessionRow } from "./SessionRow";
import "./session-list.css";

type Confirmation = { kind: "all" } | { kind: "one"; session: SessionRecord };

export function SessionList() {
    const { api, setSession } = useSession();
    const navigate = useNavigate();
    const tooltipId = useId();
    const [confirmation, setConfirmation] = useState<Confirmation | null>(null);
    const action = useAction();
    const load = useCallback((signal: AbortSignal) => listSessions(api, signal), [api]);
    const { data, error, pending, refresh } = useResource(load);
    const all = confirmation?.kind === "all";

    async function terminate(selection: Confirmation) {
        if (selection.kind === "all") {
            await signOut(api, true);
        } else {
            await endSession(api, selection.session.id);
            if (!selection.session.is_current) {
                refresh();
                return;
            }
        }
        setSession(null);
        navigate("/", { replace: true });
    }

    return (
        <section className="panel section-panel stack">
            <div className="session-list-heading">
                <h2 aria-label="Активные сессии">
                    <span className="session-list-heading__prefix">Активные </span>
                    <span className="session-list-heading__title">сессии</span>
                </h2>
                <Tooltip id={tooltipId} label="Включая текущую">
                    <Button
                        variant="danger"
                        disabled={action.busy}
                        aria-label="Завершить все сессии"
                        aria-describedby={tooltipId}
                        aria-haspopup="dialog"
                        onClick={() => setConfirmation({ kind: "all" })}
                    >
                        Завершить все<span className="session-list-heading__suffix"> сессии</span>
                    </Button>
                </Tooltip>
            </div>
            <ErrorMessage error={action.error} />
            <ErrorMessage error={error} retry={refresh} />
            {pending && !data && <Loading />}
            {data?.sessions.length === 0 && <EmptyState>Активных сессий нет.</EmptyState>}
            {data && data.sessions.length > 0 && (
                <ul className="session-list">
                    {data.sessions.map((session) => (
                        <SessionRow
                            key={session.id}
                            session={session}
                            busy={action.busy}
                            onEnd={() => setConfirmation({ kind: "one", session })}
                        />
                    ))}
                </ul>
            )}
            {confirmation && (
                <ConfirmDialog
                    title={all ? "Завершить все сессии?" : "Завершить сессию?"}
                    description={describeConfirmation(confirmation)}
                    action={all ? "Завершить все сессии" : "Завершить сессию"}
                    danger
                    onClose={() => setConfirmation(null)}
                    onConfirm={() => void action.run(() => terminate(confirmation))}
                />
            )}
        </section>
    );
}

function describeConfirmation(selection: Confirmation) {
    if (selection.kind === "all") {
        return "Вы выйдете из аккаунта на всех устройствах, включая это.";
    }

    const { browser, system } = describeSessionClient(selection.session.user_agent);
    const client = system ? `${browser} · ${system}` : browser;
    return selection.session.is_current
        ? `Вы выйдете из аккаунта в этом браузере (${client}).`
        : `Для сессии «${client}» потребуется войти в аккаунт снова.`;
}
