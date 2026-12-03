import { Radio, Trash2 } from "lucide-react";
import { useState } from "react";

import {
    channelName,
    createChannel,
    updateChannel,
    type Channel,
    type ChannelType,
} from "@/entities/channel";
import type { ApiClient } from "@/shared/api";
import { useAction } from "@/shared/lib";
import { Button, Dialog, EmptyState, ErrorMessage, Field, IconButton, Select } from "@/shared/ui";

export function ChannelList({
    channels,
    filtered,
    disabled,
    onSelect,
    onDelete,
}: {
    channels: Channel[];
    filtered: boolean;
    disabled: boolean;
    onSelect: (channel: Channel) => void;
    onDelete: (channel: Channel) => void;
}) {
    if (!channels.length) {
        return (
            <EmptyState>
                {filtered ? "Каналы по этим условиям не найдены" : "Пока нет подключённых каналов"}
            </EmptyState>
        );
    }

    return (
        <ul className="panel record-list">
            {channels.map((item) => (
                <li key={item.id} className="channel-row">
                    <span className="record-icon">
                        <Radio size={16} aria-hidden />
                    </span>
                    <div className="record-copy">
                        <strong>{item.title}</strong>
                        <p className="muted break-text">
                            {channelName[item.type]} · {item.destination}
                        </p>
                    </div>
                    <span className={`badge badge--${item.is_active ? "positive" : "neutral"}`}>
                        {item.is_active ? "Активен" : "Неактивен"}
                    </span>
                    <div className="actions channel-row__actions">
                        <Button
                            aria-haspopup="dialog"
                            disabled={disabled}
                            onClick={() => onSelect(item)}
                        >
                            Настроить
                        </Button>
                        <IconButton
                            label="Удалить канал"
                            variant="danger"
                            aria-haspopup="dialog"
                            disabled={disabled}
                            onClick={() => onDelete(item)}
                        >
                            <Trash2 size={18} aria-hidden />
                        </IconButton>
                    </div>
                </li>
            ))}
        </ul>
    );
}

export function ChannelForm({
    channel,
    api,
    onClose,
    onSaved,
}: {
    channel: Channel | undefined;
    api: ApiClient;
    onClose: () => void;
    onSaved: () => void;
}) {
    const [type, setType] = useState<ChannelType>(channel?.type ?? "telegram");
    const [destination, setDestination] = useState(channel?.destination ?? "");
    const [title, setTitle] = useState(channel?.title ?? "");
    const [token, setToken] = useState("");
    const [active, setActive] = useState(channel?.is_active ?? true);
    const action = useAction();

    return (
        <Dialog
            title={channel ? "Настройки канала" : "Подключить канал"}
            onClose={onClose}
            busy={action.busy}
        >
            <form
                className="stack"
                onSubmit={(event) => {
                    event.preventDefault();
                    void action.run(async () => {
                        if (channel) {
                            await updateChannel(api, channel, title.trim(), active, token.trim());
                        } else {
                            await createChannel(
                                api,
                                type,
                                destination.trim(),
                                title.trim(),
                                token.trim(),
                            );
                            setDestination("");
                            setTitle("");
                        }
                        setToken("");
                        onSaved();
                    });
                }}
            >
                <fieldset disabled={action.busy} className="stack">
                    {!channel && (
                        <Field label="Площадка">
                            <Select
                                value={type}
                                onChange={(event) => {
                                    setType(event.target.value as ChannelType);
                                    setDestination("");
                                    setToken("");
                                }}
                            >
                                <option value="telegram">Telegram</option>
                                <option value="vk">ВКонтакте</option>
                            </Select>
                        </Field>
                    )}
                    <Field label="Название">
                        <input
                            required={Boolean(channel)}
                            maxLength={200}
                            value={title}
                            placeholder={channel ? undefined : "Название из канала"}
                            onChange={(event) => setTitle(event.target.value)}
                        />
                    </Field>
                    {!channel && (
                        <Field
                            label={
                                type === "telegram"
                                    ? "Имя или ID канала"
                                    : "Числовой ID сообщества"
                            }
                        >
                            <input
                                required
                                maxLength={128}
                                placeholder={type === "telegram" ? "@my_channel" : "123456789"}
                                value={destination}
                                onChange={(event) => setDestination(event.target.value)}
                            />
                        </Field>
                    )}
                    <Field
                        label={
                            channel
                                ? "Новый токен"
                                : type === "telegram"
                                  ? "Токен бота"
                                  : "Токен доступа"
                        }
                    >
                        <input
                            type="password"
                            autoComplete="new-password"
                            required={!channel}
                            value={token}
                            onChange={(event) => setToken(event.target.value)}
                        />
                    </Field>
                    {channel && (
                        <>
                            <p className="muted field-hint">
                                Оставьте поле пустым, чтобы сохранить текущий токен.
                            </p>
                            <label className="check">
                                <input
                                    type="checkbox"
                                    checked={active}
                                    onChange={(event) => setActive(event.target.checked)}
                                />
                                Канал активен
                            </label>
                        </>
                    )}
                    <div className="actions">
                        <Button type="submit" variant="primary">
                            {action.busy ? "Сохраняем…" : channel ? "Сохранить" : "Подключить"}
                        </Button>
                        <Button onClick={onClose}>Отмена</Button>
                    </div>
                </fieldset>
                <ErrorMessage error={action.error} />
            </form>
        </Dialog>
    );
}
