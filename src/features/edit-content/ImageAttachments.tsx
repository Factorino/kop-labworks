import { ChevronLeft, ChevronRight, ImagePlus, X } from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";

import { mediaUrl, uploadImage } from "@/entities/media";
import type { PostContentData, PostImage } from "@/entities/post";
import type { ApiClient } from "@/shared/api";
import { useAction } from "@/shared/lib";
import { Button, ErrorMessage, Field, IconButton } from "@/shared/ui";

export function ImageAttachments({
    api,
    content,
    editable,
    canUpload,
    onChange,
    onUploadState,
}: {
    api: ApiClient;
    content: PostContentData;
    editable: boolean;
    canUpload: boolean;
    onChange: (update: (current: PostContentData) => PostContentData) => void;
    onUploadState: (uploading: boolean) => void;
}) {
    const [selection, setSelection] = useState<{ ordinal: number; confirmRemoval?: boolean }>();
    const selected = selection?.ordinal;
    const input = useRef<HTMLInputElement>(null);
    const strip = useRef<HTMLDivElement>(null);
    const settings = useRef<HTMLDivElement>(null);
    const pending = useRef<AbortController>(null);
    const settingsId = useId();
    const upload = useAction();
    const attachments = content.blocks.flatMap((block, index) =>
        block.type === "image" ? [{ image: block, index }] : [],
    );
    const active = selected === undefined ? undefined : attachments[selected];

    useEffect(() => () => pending.current?.abort(), []);

    useEffect(() => {
        if (selected === undefined) return;

        function clearSelection(event: MouseEvent) {
            const target = event.target;
            if (!(target instanceof Element)) return;
            const thumbnail = target.closest(".rich-editor__thumbnail");
            if (strip.current?.contains(thumbnail) || settings.current?.contains(target)) return;
            setSelection(undefined);
        }

        document.addEventListener("click", clearSelection, true);
        return () => document.removeEventListener("click", clearSelection, true);
    }, [selected]);

    if (!canUpload && !attachments.length) return null;

    async function addImages(files: File[]) {
        const controller = new AbortController();
        pending.current = controller;
        onUploadState(true);
        try {
            for (const file of files) {
                const { media } = await uploadImage(api, file, controller.signal);
                if (controller.signal.aborted) return;
                onChange(({ blocks }) => ({
                    blocks: [...blocks, { type: "image", media_id: media.id }],
                }));
            }
        } finally {
            pending.current = null;
            if (!controller.signal.aborted) onUploadState(false);
        }
    }

    function updateImage(index: number, patch: Partial<Pick<PostImage, "alt" | "caption">>) {
        onChange(({ blocks }) => ({
            blocks: blocks.map((block, position) =>
                block.type === "image" && position === index ? { ...block, ...patch } : block,
            ),
        }));
    }

    function selectImage(index: number, ordinal: number) {
        if (selected !== ordinal) {
            setSelection({ ordinal });
        } else if (selection?.confirmRemoval) {
            removeImage(index, ordinal + Number(canUpload));
        } else {
            setSelection({ ordinal, confirmRemoval: true });
        }
    }

    function moveImage(from: number, to: number) {
        const source = attachments[from];
        const target = attachments[to];
        if (!source || !target) return;
        onChange(({ blocks }) => {
            const first = blocks[source.index];
            const second = blocks[target.index];
            if (first?.type !== "image" || second?.type !== "image") return { blocks };
            const next = [...blocks];
            next[source.index] = second;
            next[target.index] = first;
            return { blocks: next };
        });
        setSelection({ ordinal: to });
    }

    function removeImage(index: number, ordinal: number) {
        onChange(({ blocks }) => ({ blocks: blocks.filter((_, position) => position !== index) }));
        setSelection(undefined);
        requestAnimationFrame(() => {
            const buttons = strip.current?.querySelectorAll("button");
            (buttons?.[ordinal] ?? buttons?.[ordinal - 1] ?? buttons?.[0])?.focus();
        });
    }

    return (
        <fieldset
            className="rich-editor__images compact-stack"
            aria-label="Фотографии записи"
            disabled={!editable}
        >
            <div className="rich-editor__image-row" ref={strip}>
                {canUpload && (
                    <>
                        <input
                            className="visually-hidden"
                            type="file"
                            multiple
                            accept="image/png,image/jpeg,image/webp,image/gif"
                            tabIndex={-1}
                            aria-label="Файлы изображений"
                            ref={input}
                            onChange={(event) => {
                                const files = Array.from(event.currentTarget.files ?? []);
                                event.currentTarget.value = "";
                                if (files.length) void upload.run(() => addImages(files));
                            }}
                        />
                        {attachments.length ? (
                            <IconButton
                                label={upload.busy ? "Загрузка фото" : "Добавить фото"}
                                onClick={() => input.current?.click()}
                            >
                                <ImagePlus size={20} aria-hidden />
                            </IconButton>
                        ) : (
                            <Button onClick={() => input.current?.click()}>
                                <ImagePlus size={20} aria-hidden />
                                {upload.busy ? "Загрузка фото…" : "Добавить фото"}
                            </Button>
                        )}
                    </>
                )}
                {attachments.length > 0 && (
                    <div className="rich-editor__image-strip">
                        {attachments.map(({ image, index }, ordinal) => {
                            const expanded = selected === ordinal;
                            const confirming = expanded && selection?.confirmRemoval;
                            const label = `${ordinal + 1}${image.alt ? ` — ${image.alt}` : ""}`;

                            return (
                                <button
                                    key={`${image.media_id}-${ordinal}`}
                                    className="rich-editor__thumbnail"
                                    type="button"
                                    aria-label={
                                        confirming ? `Удалить фото ${label}` : `Фото ${label}`
                                    }
                                    title={
                                        expanded && !confirming
                                            ? "Отметить фото для удаления"
                                            : undefined
                                    }
                                    aria-expanded={expanded}
                                    aria-controls={expanded ? settingsId : undefined}
                                    onClick={() => selectImage(index, ordinal)}
                                    onBlur={() => {
                                        if (confirming) setSelection({ ordinal });
                                    }}
                                    onKeyDown={(event) => {
                                        if (!expanded || event.key !== "Escape") return;
                                        event.preventDefault();
                                        setSelection(confirming ? { ordinal } : undefined);
                                    }}
                                >
                                    <img src={mediaUrl(image.media_id)} alt="" loading="lazy" />
                                    {confirming && (
                                        <span
                                            className="rich-editor__thumbnail-remove"
                                            aria-hidden
                                        >
                                            <X size={28} />
                                        </span>
                                    )}
                                </button>
                            );
                        })}
                    </div>
                )}
            </div>
            <ErrorMessage error={upload.error} />
            {active && selected !== undefined && (
                <div
                    className="rich-editor__image-settings compact-stack"
                    id={settingsId}
                    ref={settings}
                >
                    <Field label="Описание изображения">
                        <input
                            maxLength={500}
                            value={active.image.alt ?? ""}
                            onChange={(event) =>
                                updateImage(active.index, { alt: event.target.value })
                            }
                        />
                    </Field>
                    <Field label="Подпись">
                        <input
                            maxLength={500}
                            value={active.image.caption ?? ""}
                            onChange={(event) =>
                                updateImage(active.index, { caption: event.target.value })
                            }
                        />
                    </Field>
                    {attachments.length > 1 && (
                        <div className="rich-editor__image-actions">
                            <IconButton
                                label="Переместить фото влево"
                                aria-disabled={selected === 0}
                                onClick={() => moveImage(selected, selected - 1)}
                            >
                                <ChevronLeft size={18} aria-hidden />
                            </IconButton>
                            <IconButton
                                label="Переместить фото вправо"
                                aria-disabled={selected === attachments.length - 1}
                                onClick={() => moveImage(selected, selected + 1)}
                            >
                                <ChevronRight size={18} aria-hidden />
                            </IconButton>
                        </div>
                    )}
                </div>
            )}
        </fieldset>
    );
}
