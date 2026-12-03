import { Radio, Send } from "lucide-react";

import { channelDeliveryLabel, deliveryTone, type Delivery } from "@/entities/delivery";
import type { PostStatus, PublicPostChannel } from "@/entities/post";
import { safeLink } from "@/shared/lib";
import { Popover } from "@/shared/ui";

import "./post-channels.css";

interface Entry {
    id: string;
    type: string;
    title: string;
    status?: string;
    tone?: string;
    url?: string | null;
}

function marker(entry: Entry, indicator = false) {
    return (
        <span className="channel-chip" aria-hidden="true">
            {entry.type === "telegram" ? (
                <Send size={14} />
            ) : entry.type === "vk" ? (
                <span className="vk-chip">ВК</span>
            ) : (
                <Radio size={14} />
            )}
            {indicator && entry.tone === "warning" && <span className="channel-chip__warning" />}
        </span>
    );
}

export function ChannelStack({
    channels = [],
    deliveries,
    postStatus = "published",
}: {
    channels?: PublicPostChannel[];
    deliveries?: Delivery[] | undefined;
    postStatus?: PostStatus;
}) {
    const entries: Entry[] =
        deliveries === undefined
            ? channels.map(({ type, title, external_url }, index) => ({
                  id: String(index),
                  type,
                  title,
                  url: external_url ? safeLink(external_url) : null,
              }))
            : deliveries
                  .filter(
                      (delivery) =>
                          delivery.selected ||
                          delivery.is_published ||
                          delivery.sync_state !== "synced",
                  )
                  .map((delivery) => ({
                      id: delivery.target_id,
                      type: delivery.channel.type,
                      title: delivery.channel.title,
                      status: channelDeliveryLabel(delivery, postStatus),
                      tone: deliveryTone(delivery),
                      url: delivery.external_url ? safeLink(delivery.external_url) : null,
                  }));
    if (!entries.length) return null;

    return (
        <Popover
            className="channel-stack"
            label={`Каналы публикации, ${entries.length}`}
            trigger={
                <>
                    {entries.slice(0, 3).map((entry) => (
                        <span className="channel-stack__item" key={entry.id}>
                            {marker(entry, true)}
                        </span>
                    ))}
                    {entries.length > 3 && (
                        <span className="channel-stack__count" aria-hidden>
                            +{entries.length - 3}
                        </span>
                    )}
                </>
            }
        >
            {() => (
                <ul className="channel-popover-list">
                    {entries.map((entry) => (
                        <li key={entry.id}>
                            {marker(entry)}
                            <div>
                                {entry.url ? (
                                    <a href={entry.url} target="_blank" rel="noreferrer">
                                        {entry.title}
                                    </a>
                                ) : (
                                    <span>{entry.title}</span>
                                )}
                                {entry.status && (
                                    <span
                                        className={`channel-popover-status channel-popover-status--${entry.tone}`}
                                    >
                                        {entry.status}
                                    </span>
                                )}
                            </div>
                        </li>
                    ))}
                </ul>
            )}
        </Popover>
    );
}
