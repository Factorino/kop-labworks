import { Plus } from "lucide-react";
import { useCallback, useState } from "react";

import { channelName, deleteChannel, listChannels, type Channel } from "@/entities/channel";
import { useSession } from "@/entities/session";
import { ListControls, useListQuery, type FilterGroup } from "@/features/list-controls";
import { useAction, useResource } from "@/shared/lib";
import { Button, ConfirmDialog, ErrorMessage, Loading } from "@/shared/ui";
import { ChannelForm, ChannelList } from "@/widgets/channel-list";

const groups: readonly FilterGroup[] = [
    {
        key: "type",
        label: "Площадка",
        options: Object.entries(channelName).map(([value, label]) => ({ value, label })),
    },
    {
        key: "activity",
        label: "Активность",
        options: [
            { value: "active", label: "Активные" },
            { value: "inactive", label: "Неактивные" },
        ],
    },
];
const sorts = [
    { value: "title", label: "По названию" },
    { value: "type", label: "По площадке" },
    { value: "created_at", label: "По дате подключения" },
] as const;
const order = new Intl.Collator("ru", { sensitivity: "base" });

export function ChannelsPage() {
    const { api } = useSession();
    const controls = useListQuery(groups, sorts);
    const [opened, setOpened] = useState<Channel | "new" | null>(null);
    const [deleting, setDeleting] = useState<Channel | null>(null);
    const [notice, setNotice] = useState("");
    const deletion = useAction();
    const load = useCallback((signal: AbortSignal) => listChannels(api, signal), [api]);
    const { data, error, pending, refresh } = useResource(load);
    const { type, activity } = controls.filters;
    const term = controls.query.toLocaleLowerCase("ru");

    const channels = data?.channels
        .filter(
            (channel) =>
                (!type || channel.type === type) &&
                (!activity || channel.is_active === (activity === "active")) &&
                (!term ||
                    channel.title.toLocaleLowerCase("ru").includes(term) ||
                    channel.destination.toLocaleLowerCase("ru").includes(term)),
        )
        .sort((left, right) => {
            if (controls.sort === "created_at") {
                return (
                    Date.parse(right.created_at) - Date.parse(left.created_at) ||
                    order.compare(left.title, right.title)
                );
            }
            if (controls.sort === "type") {
                return (
                    order.compare(channelName[left.type], channelName[right.type]) ||
                    order.compare(left.title, right.title)
                );
            }
            return order.compare(left.title, right.title);
        });

    return (
        <section className="stack">
            <div className="page-heading">
                <h1>Каналы</h1>
                <Button
                    variant="primary"
                    aria-haspopup="dialog"
                    disabled={deletion.busy}
                    onClick={() => {
                        setNotice("");
                        deletion.clearError();
                        setOpened("new");
                    }}
                >
                    <Plus size={16} aria-hidden />
                    Подключить канал
                </Button>
            </div>
            <ListControls
                label="Поиск по названию или адресу"
                groups={groups}
                sorts={sorts}
                state={controls}
            />
            {notice && (
                <p className="success-message" role="status">
                    {notice}
                </p>
            )}
            {pending && !data && <Loading />}
            <ErrorMessage error={error} retry={refresh} />
            <ErrorMessage error={deletion.error} />
            {channels && (
                <ChannelList
                    channels={channels}
                    filtered={Boolean(term || type || activity)}
                    disabled={deletion.busy}
                    onSelect={(channel) => {
                        setNotice("");
                        deletion.clearError();
                        setOpened(channel);
                    }}
                    onDelete={(channel) => {
                        setNotice("");
                        deletion.clearError();
                        setDeleting(channel);
                    }}
                />
            )}
            {deleting && (
                <ConfirmDialog
                    title={`Удалить канал «${deleting.title}»?`}
                    description="Канал будет отвязан от записей. Записи останутся в блоге, а опубликованные копии — на площадке."
                    action="Удалить канал"
                    danger
                    onClose={() => setDeleting(null)}
                    onConfirm={() =>
                        void deletion.run(async () => {
                            await deleteChannel(api, deleting.id);
                            setNotice("Канал удалён");
                            refresh();
                        })
                    }
                />
            )}
            {opened && (
                <ChannelForm
                    key={opened === "new" ? opened : opened.id}
                    channel={opened === "new" ? undefined : opened}
                    api={api}
                    onClose={() => setOpened(null)}
                    onSaved={() => {
                        setNotice(
                            opened === "new" ? "Канал подключён" : "Настройки канала сохранены",
                        );
                        setOpened(null);
                        refresh();
                    }}
                />
            )}
        </section>
    );
}
