import { useCallback, useState } from "react";
import { useBeforeUnload, useNavigate } from "react-router-dom";

import { listChannels } from "@/entities/channel";
import { getDelivery, retryDelivery, setPostChannels, type Delivery } from "@/entities/delivery";
import {
    createPost,
    editorUrl,
    getPost,
    PostContent,
    publicPostUrl,
    transitionPost,
    updatePost,
    type Post,
    type PostContentData,
    type PostDraft,
    type PostStatus,
} from "@/entities/post";
import { useSession } from "@/entities/session";
import { ContentEditor, hasInvalidLinks } from "@/features/edit-content";
import { useLiveRefresh } from "@/features/live-updates";
import { useReaderRoute } from "@/features/view-mode";
import { HttpError } from "@/shared/api";
import { useAction, useResource } from "@/shared/lib";
import { Button, ConfirmDialog, EmptyState, ErrorMessage, Field, Loading } from "@/shared/ui";
import { PublicationPanel } from "./PublicationPanel";

import "./editor.css";

type Confirmation = "unpublish" | "delete" | "reload";
type Snapshot = { id: string; slug: string; revision: number; status: PostStatus };

const confirmations = {
    unpublish: [
        "Снять запись с публикации?",
        "Статья исчезнет из блога. Статусы удаления внешних копий появятся в списке каналов.",
        "Снять с публикации",
    ],
    delete: [
        "Удалить запись?",
        "Запись исчезнет из кабинета и блога. Внешние копии будут удаляться в каналах.",
        "Удалить",
    ],
    reload: [
        "Загрузить версию с сервера?",
        "Текущие несохранённые правки в редакторе будут заменены.",
        "Загрузить версию",
    ],
} as const;

export function PostEditor({
    initial,
    initialNotice = "",
}: {
    initial: Post | undefined;
    initialNotice?: string;
}) {
    const { api, session } = useSession();
    const permissions = session?.user.permissions ?? [];
    const canEdit = permissions.includes("manage_posts");
    const navigate = useNavigate();
    const [snapshot, setSnapshot] = useState<Snapshot | undefined>(initial);
    const [title, setTitle] = useState(initial?.title ?? "");
    const [slug, setSlug] = useState(initial?.slug ?? "");
    const [content, setContent] = useState<PostContentData>(initial?.content ?? { blocks: [] });
    const [editorVersion, setEditorVersion] = useState(0);
    const [edited, setEdited] = useState(false);
    const [uploading, setUploading] = useState(false);
    const [preview, setPreview] = useState(false);
    const [notice, setNotice] = useState(initialNotice);
    const [confirmation, setConfirmation] = useState<Confirmation | null>(null);
    const [selectedOverride, setSelectedOverride] = useState<string[] | null>(null);
    const [justSavedSelection, setJustSavedSelection] = useState<{
        ids: string[];
        before: Delivery[] | undefined;
    }>();
    const action = useAction();

    const loadChannels = useCallback((signal: AbortSignal) => listChannels(api, signal), [api]);
    const channels = useResource(loadChannels);
    const postId = snapshot?.id;
    const loadDelivery = useCallback(
        (signal: AbortSignal) =>
            postId ? getDelivery(api, postId, signal) : Promise.resolve({ deliveries: [] }),
        [api, postId],
    );
    const delivery = useResource(loadDelivery);
    useLiveRefresh("delivery.changed", delivery.refresh, postId);

    const deliveries = delivery.data?.deliveries;
    const fromApi =
        deliveries?.filter((target) => target.selected).map((target) => target.channel.id) ?? [];
    const baseline =
        justSavedSelection && (justSavedSelection.before === deliveries || !deliveries)
            ? justSavedSelection.ids
            : fromApi;
    const selected = selectedOverride ?? baseline;
    const selectionChanged =
        selectedOverride !== null &&
        (selected.length !== baseline.length || selected.some((id) => !baseline.includes(id)));
    const dirty = edited || selectionChanged;
    const status = snapshot?.status ?? "draft";
    const ready = Boolean(channels.data) && (!postId || Boolean(delivery.data));
    const stale =
        action.error instanceof HttpError && action.error.code === "stale_revision_error";

    useReaderRoute(
        useCallback(() => {
            if (action.busy || uploading) return null;
            if (dirty && !window.confirm("Выйти из редактора и сбросить несохранённые изменения?"))
                return null;
            return status === "published" && snapshot?.slug ? publicPostUrl(snapshot.slug) : "/";
        }, [action.busy, dirty, snapshot?.slug, status, uploading]),
    );

    useBeforeUnload(
        useCallback(
            (event) => {
                if (dirty || uploading) {
                    event.preventDefault();
                    event.returnValue = "";
                }
            },
            [dirty, uploading],
        ),
    );

    function editContent(update: (current: PostContentData) => PostContentData) {
        setContent(update);
        setEdited(true);
        setNotice("");
    }

    async function save(publish: boolean) {
        setNotice("");
        if (!title.trim()) throw new HttpError(400, "empty_title", null);
        if (publish && !content.blocks.length) throw new HttpError(409, "empty_post_error", null);
        if (hasInvalidLinks(content)) throw new HttpError(400, "invalid_link", null);
        const draft: PostDraft = { title: title.trim(), slug: slug.trim(), content };
        let saved = snapshot;
        if (!saved) {
            const result = await createPost(api, draft);
            saved = {
                id: result.post_id,
                slug: result.slug,
                revision: result.revision,
                status: "draft",
            };
        } else if (edited) {
            const result = await updatePost(api, saved.id, saved.revision, draft);
            saved = { ...saved, slug: result.slug, revision: result.revision };
        }

        setSnapshot(saved);
        setTitle(draft.title);
        setSlug(saved.slug);
        setEdited(false);

        if (selectionChanged) {
            const result = await setPostChannels(api, saved.id, selected);
            setJustSavedSelection({ ids: result.channel_ids, before: deliveries });
            setSelectedOverride(null);
            delivery.refresh();
        }

        if (publish) {
            const result = await transitionPost(api, saved.id, "publish");
            setSnapshot({ ...saved, status: result.status, revision: result.revision });
            delivery.refresh();
        }

        if (!initial) {
            navigate(editorUrl(saved.id), {
                replace: true,
                state: { notice: publish ? "Запись опубликована в блоге." : "Черновик сохранён." },
            });
            return;
        }
        setNotice(publish ? "Запись опубликована в блоге." : "Изменения сохранены.");
    }

    async function runConfirmation(operation: Confirmation) {
        if (!snapshot) return;
        setNotice("");

        if (operation === "reload") {
            const { post } = await getPost(api, snapshot.id);
            setSnapshot(post);
            setTitle(post.title);
            setSlug(post.slug);
            setContent(post.content);
            setEditorVersion((version) => version + 1);
            setEdited(false);
            return;
        }

        const result = await transitionPost(api, snapshot.id, operation);
        if (operation === "delete") {
            navigate("/admin/posts", { replace: true });
            return;
        }

        setSnapshot({
            ...snapshot,
            status: result.status,
            revision:
                result.revision === snapshot.revision + 1 ? result.revision : snapshot.revision,
        });
        delivery.refresh();
        setNotice("Запись снята с публикации.");
    }

    return (
        <form
            className="stack"
            onSubmit={(event) => {
                event.preventDefault();
                if (!canEdit || uploading) return;
                const submitter = (event.nativeEvent as SubmitEvent).submitter;
                const publish =
                    submitter instanceof HTMLButtonElement && submitter.value === "publish";
                if (publish && !ready) return;
                void action.run(() => save(publish));
            }}
        >
            <ErrorMessage error={action.error} />
            {stale && (
                <Button className="small-button" onClick={() => setConfirmation("reload")}>
                    Загрузить версию с сервера
                </Button>
            )}
            {notice && (
                <p className="success-message" role="status">
                    {notice}
                </p>
            )}
            <fieldset disabled={action.busy} className="editor-layout">
                <section className="panel editor-main stack">
                    <fieldset disabled={!canEdit} className="stack">
                        <Field label="Заголовок">
                            <input
                                required
                                maxLength={200}
                                value={title}
                                onChange={(event) => {
                                    setTitle(event.target.value);
                                    setEdited(true);
                                    setNotice("");
                                }}
                            />
                        </Field>
                        <Field label="Адрес статьи">
                            <input
                                maxLength={120}
                                required={Boolean(snapshot)}
                                pattern="[a-z0-9]+(?:-[a-z0-9]+)*"
                                title="Строчные латинские буквы и цифры, слова через дефис"
                                placeholder="Заполнится при сохранении"
                                value={slug}
                                onChange={(event) => {
                                    setSlug(event.target.value);
                                    setEdited(true);
                                    setNotice("");
                                }}
                            />
                        </Field>
                    </fieldset>
                    <div className="editor-toolbar">
                        <h2>Содержимое</h2>
                        <Button aria-pressed={preview} onClick={() => setPreview(!preview)}>
                            {preview ? "К редактированию" : "Предпросмотр"}
                        </Button>
                    </div>
                    {canEdit && (
                        <fieldset hidden={preview}>
                            <ContentEditor
                                key={editorVersion}
                                api={api}
                                content={content}
                                editable={!preview && !action.busy && !uploading}
                                onChange={editContent}
                                canUpload={permissions.includes("manage_media")}
                                onUploadState={setUploading}
                            />
                        </fieldset>
                    )}
                    {(preview || !canEdit) && (
                        <div className="editor-preview stack">
                            {title && <h2>{title}</h2>}
                            {content.blocks.length ? (
                                <PostContent content={content} />
                            ) : (
                                <EmptyState>Запись пока пуста.</EmptyState>
                            )}
                        </div>
                    )}
                    {preview && <p className="muted">Предпросмотр статьи в веб-блоге</p>}
                </section>
                <aside className="stack editor-sidebar">
                    <fieldset className="panel section-panel stack" disabled={uploading}>
                        <PublicationPanel
                            status={status}
                            slug={snapshot?.slug}
                            canEdit={canEdit}
                            canDelete={permissions.includes("delete_posts")}
                            canConfigureChannels={permissions.includes("manage_channels")}
                            ready={ready}
                            channels={channels.data?.channels ?? []}
                            deliveries={deliveries}
                            selected={selected}
                            onSelect={(ids) => {
                                setSelectedOverride(ids);
                                setNotice("");
                            }}
                            onRetry={(target) =>
                                void action.run(async () => {
                                    await retryDelivery(api, target.target_id);
                                    delivery.refresh();
                                })
                            }
                            onUnpublish={() => setConfirmation("unpublish")}
                            onDelete={() => setConfirmation("delete")}
                        >
                            {((channels.pending && !channels.data) ||
                                (postId && delivery.pending && !deliveries)) && <Loading />}
                            <ErrorMessage error={channels.error} retry={channels.refresh} />
                            <ErrorMessage error={delivery.error} retry={delivery.refresh} />
                        </PublicationPanel>
                    </fieldset>
                </aside>
            </fieldset>
            {confirmation && (
                <ConfirmDialog
                    title={confirmations[confirmation][0]}
                    description={confirmations[confirmation][1]}
                    action={confirmations[confirmation][2]}
                    onClose={() => setConfirmation(null)}
                    danger={confirmation === "delete"}
                    onConfirm={() => void action.run(() => runConfirmation(confirmation))}
                />
            )}
        </form>
    );
}
