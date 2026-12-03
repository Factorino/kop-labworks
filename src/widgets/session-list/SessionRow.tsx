import { ChevronDown, LogOut } from "lucide-react";
import { useId, useState } from "react";

import type { SessionRecord } from "@/entities/session";
import { formatDateTime } from "@/shared/lib";
import { CopyableValue, IconButton } from "@/shared/ui";

import { describeSessionClient, formatSessionActivity } from "./session-display";

export function SessionRow({
    session,
    busy,
    onEnd,
}: {
    session: SessionRecord;
    busy: boolean;
    onEnd: () => void;
}) {
    const nameId = useId();
    const detailsId = useId();
    const [expanded, setExpanded] = useState(false);
    const { browser, system } = describeSessionClient(session.user_agent);
    const summary = [system, session.is_current && "Эта сессия"].filter(Boolean).join(" · ");
    const activity = formatDateTime(session.last_seen_at);
    const userAgent = session.user_agent?.trim() ? session.user_agent : null;

    return (
        <li className="session-row">
            <div className="session-row__client">
                {userAgent ? (
                    <button
                        type="button"
                        className="session-row__details-button"
                        aria-label={`Подробности сессии ${browser}`}
                        aria-expanded={expanded}
                        aria-controls={detailsId}
                        onClick={() => setExpanded(!expanded)}
                    >
                        <strong id={nameId}>{browser}</strong>
                        <ChevronDown size={16} aria-hidden />
                    </button>
                ) : (
                    <strong id={nameId}>{browser}</strong>
                )}
                {summary && <p className="session-row__summary muted">{summary}</p>}
            </div>
            <time
                className="session-row__activity muted"
                dateTime={session.last_seen_at}
                title={activity}
                aria-label={`Последняя активность ${activity}`}
            >
                {formatSessionActivity(session.last_seen_at)}
            </time>
            <IconButton
                label="Завершить сессию"
                className="session-row__end"
                aria-describedby={nameId}
                aria-haspopup="dialog"
                disabled={busy}
                onClick={onEnd}
            >
                <LogOut size={18} aria-hidden />
            </IconButton>
            {userAgent && (
                <div className="session-row__details muted" id={detailsId} hidden={!expanded}>
                    {expanded && <CopyableValue label="данные браузера" value={userAgent} />}
                </div>
            )}
        </li>
    );
}
