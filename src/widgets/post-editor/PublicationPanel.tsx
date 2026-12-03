import {
    Check,
    CircleAlert,
    CircleMinus,
    Clock,
    ExternalLink,
    ListOrdered,
    PowerOff,
    RotateCcw,
    Send,
    Trash2,
    TriangleAlert,
    type LucideIcon,
} from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router-dom";

import type { Channel } from "@/entities/channel";
import { channelDeliveryLabel, deliveryTone, type Delivery } from "@/entities/delivery";
import { postStatusLabel, publicPostUrl, type PostStatus } from "@/entities/post";
import { formatDateTime, safeLink } from "@/shared/lib";
import { Button, EmptyState, IconButton, Popover, Tooltip } from "@/shared/ui";

type ChannelSummary = Pick<Channel, "id" | "title" | "is_active">;

type ChannelStatus = {
    title: string;
    tone: ReturnType<typeof deliveryTone>;
    Icon: LucideIcon;
    details: string[];
};

const syncIcons: Record<Delivery["sync_state"], LucideIcon> = {
    synced: Check,
    pending: Clock,
    queued: ListOrdered,
    in_flight: Send,
    failed: CircleAlert,
    needs_review: TriangleAlert,
};

export function PublicationPanel({
    status,
    slug,
    canDelete,
    canEdit,
    canConfigureChannels,
    ready,
    channels,
    deliveries = [],
    selected,
    onSelect,
    onRetry,
    onUnpublish,
    onDelete,
    children,
}: {
    status: PostStatus;
    slug: string | undefined;
    canDelete: boolean;
    canEdit: boolean;
    canConfigureChannels: boolean;
    ready: boolean;
    channels: Channel[];
    deliveries: Delivery[] | undefined;
    selected: string[];
    onSelect: (ids: string[]) => void;
    onRetry: (target: Delivery) => void;
    onUnpublish: () => void;
    onDelete: () => void;
    children: ReactNode;
}) {
    const channelIds = new Set(channels.map(({ id }) => id));
    const deliveryByChannel = new Map(deliveries.map((target) => [target.channel.id, target]));
    const rows = [
        ...channels,
        ...deliveries
            .filter(({ channel }) => !channelIds.has(channel.id))
            .map(({ channel }) => channel),
    ];
    const canRemove = canDelete && Boolean(slug);

    return (
        <>
            <div className="delivery-heading">
                <h2>
                    {status === "published" && slug ? (
                        <Link
                            className="publication-link"
                            to={publicPostUrl(slug)}
                            target="_blank"
                            rel="noreferrer"
                        >
                            Публикация
                            <ExternalLink size={16} aria-hidden />
                        </Link>
                    ) : (
                        "Публикация"
                    )}
                </h2>
                <span
                    className={`badge badge--${status === "published" ? "positive" : "neutral"}`}
                >
                    {postStatusLabel[status]}
                </span>
            </div>

            <fieldset className="compact-stack">
                <legend>Внешние каналы</legend>
                {children}
                {rows.length > 0 ? (
                    <ul className="publication-channels">
                        {rows.map((channel) => {
                            const checked = selected.includes(channel.id);
                            return (
                                <ChannelRow
                                    key={channel.id}
                                    channel={channel}
                                    delivery={deliveryByChannel.get(channel.id)}
                                    status={status}
                                    checked={checked}
                                    disabled={!canEdit || !ready || !channelIds.has(channel.id)}
                                    canRetry={canEdit}
                                    onRetry={onRetry}
                                    onToggle={() =>
                                        onSelect(
                                            checked
                                                ? selected.filter((id) => id !== channel.id)
                                                : [...selected, channel.id],
                                        )
                                    }
                                />
                            );
                        })}
                    </ul>
                ) : (
                    ready && <EmptyState>Внешние каналы ещё не подключены.</EmptyState>
                )}
            </fieldset>
            {ready && rows.length === 0 && canConfigureChannels && (
                <Link to="/admin/channels">Подключить канал</Link>
            )}
            {(canEdit || canRemove) && (
                <div className="publication-actions">
                    {canEdit && (
                        <>
                            <Button type="submit" name="operation" value="save">
                                {status === "draft" ? "Сохранить черновик" : "Сохранить изменения"}
                            </Button>
                            {status === "published" ? (
                                <Button onClick={onUnpublish}>Снять с публикации</Button>
                            ) : (
                                <Button
                                    variant="primary"
                                    type="submit"
                                    name="operation"
                                    value="publish"
                                    disabled={!ready}
                                >
                                    Опубликовать
                                </Button>
                            )}
                        </>
                    )}
                    {canRemove && (
                        <Button variant="danger" onClick={onDelete}>
                            Удалить запись
                        </Button>
                    )}
                </div>
            )}
        </>
    );
}

function ChannelRow({
    channel,
    status,
    delivery,
    checked,
    disabled,
    canRetry,
    onToggle,
    onRetry,
}: {
    channel: ChannelSummary;
    status: PostStatus;
    delivery: Delivery | undefined;
    checked: boolean;
    disabled: boolean;
    canRetry: boolean;
    onToggle: () => void;
    onRetry: (target: Delivery) => void;
}) {
    const problem = delivery?.sync_state === "failed" || delivery?.sync_state === "needs_review";
    const link = delivery?.external_url ? safeLink(delivery.external_url) : null;
    const indicator = channelStatus(channel.is_active, checked, status, delivery, problem);
    const retry = problem && canRetry;

    return (
        <li className="publication-channel">
            <div className="publication-channel__heading">
                <div className="publication-channel__identity">
                    <label className="publication-channel__choice">
                        <input
                            type="checkbox"
                            checked={checked}
                            disabled={disabled || (!channel.is_active && !checked)}
                            onChange={onToggle}
                        />
                        <span>{channel.title}</span>
                    </label>
                    {indicator && <StatusIndicator status={indicator} />}
                </div>
                {(link || retry) && (
                    <div className="publication-channel__actions">
                        {retry && delivery && (
                            <IconButton
                                className="publication-channel__action"
                                label="Повторить доставку"
                                onClick={() => onRetry(delivery)}
                            >
                                <RotateCcw size={16} aria-hidden />
                            </IconButton>
                        )}
                        {link && (
                            <Tooltip label="Открыть в канале">
                                <a
                                    className="button button--quiet icon-button publication-channel__action"
                                    aria-label="Открыть в канале"
                                    href={link}
                                    target="_blank"
                                    rel="noreferrer"
                                >
                                    <ExternalLink size={16} aria-hidden />
                                </a>
                            </Tooltip>
                        )}
                    </div>
                )}
            </div>
        </li>
    );
}

function StatusIndicator({ status: { title, tone, Icon, details } }: { status: ChannelStatus }) {
    return (
        <div className="publication-channel__status">
            <Popover
                label={title}
                tooltip={[title, ...details].join("\n")}
                className={`icon-button publication-channel__indicator publication-channel__indicator--${tone}`}
                trigger={<Icon size={15} aria-hidden />}
                compact
            >
                {() => (
                    <div className="publication-channel__details compact-stack">
                        <strong>{title}</strong>
                        {details.map((detail) => (
                            <p key={detail}>{detail}</p>
                        ))}
                    </div>
                )}
            </Popover>
        </div>
    );
}

function channelStatus(
    active: boolean,
    checked: boolean,
    postStatus: PostStatus,
    delivery: Delivery | undefined,
    problem: boolean,
): ChannelStatus | undefined {
    if (!delivery) {
        if (!active) return { title: "Неактивен", tone: "neutral", Icon: PowerOff, details: [] };
        if (checked) {
            return { title: "Выбран для публикации", tone: "neutral", Icon: Check, details: [] };
        }
        return;
    }

    const removing = delivery.desired === "absent" && delivery.is_published;
    const details: string[] = [];
    if (!active) details.push("Канал неактивен.");
    if (problem) {
        if (removing) {
            details.push("Удаление внешней копии");
        }
        details.push(delivery.last_error || "Доставка требует проверки.");
    }
    if (delivery.next_retry_at) {
        details.push(`Следующая попытка ${formatDateTime(delivery.next_retry_at)}`);
    }

    let Icon = syncIcons[delivery.sync_state];
    if (delivery.sync_state === "synced" && !delivery.is_published) {
        Icon = delivery.selected && postStatus === "draft" ? Check : CircleMinus;
    } else if (delivery.sync_state === "in_flight" && removing) {
        Icon = Trash2;
    }

    return {
        title: channelDeliveryLabel(delivery, postStatus),
        tone: deliveryTone(delivery),
        Icon,
        details,
    };
}
