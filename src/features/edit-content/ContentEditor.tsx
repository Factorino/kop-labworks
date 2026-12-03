import type { Editor } from "@tiptap/core";
import { PluginKey, TextSelection } from "@tiptap/pm/state";
import { EditorContent, useEditor } from "@tiptap/react";
import { BubbleMenu } from "@tiptap/react/menus";
import { Plus } from "lucide-react";
import { useEffect, useLayoutEffect, useRef, useState } from "react";

import type { PostContentData } from "@/entities/post";
import type { ApiClient } from "@/shared/api";
import { safeLink } from "@/shared/lib";
import { Button, Dialog, Field } from "@/shared/ui";

import { insertTextBlock } from "./editor-blocks";
import { editorExtensions } from "./editor-extensions";
import { BlockControls, InlineControls, TextBlockTypes } from "./FormatControls";
import { ImageAttachments } from "./ImageAttachments";
import { editorDocument, postContent, replaceBody } from "./model";

import "./content-editor.css";

const selectionMenu = new PluginKey("postSelectionMenu");

export function ContentEditor({
    api,
    content,
    editable,
    onChange,
    canUpload,
    onUploadState,
}: {
    api: ApiClient;
    content: PostContentData;
    editable: boolean;
    onChange: (update: (current: PostContentData) => PostContentData) => void;
    canUpload: boolean;
    onUploadState: (uploading: boolean) => void;
}) {
    const [initial] = useState(() => editorDocument(content));
    const toolbar = useRef<HTMLDivElement>(null);
    const editorLayout = useRef<HTMLDivElement>(null);
    const [linkOpen, setLinkOpen] = useState(false);
    const restoreFocus = useRef(false);
    const editor = useEditor({
        extensions: editorExtensions,
        content: initial,
        editable,
        immediatelyRender: false,
        shouldRerenderOnTransaction: false,
        editorProps: {
            attributes: {
                class: "post-content rich-editor__surface",
                role: "textbox",
                "aria-label": "Текст записи",
                "aria-multiline": "true",
            },
            handleDOMEvents: {
                contextmenu(view, event) {
                    const { selection } = view.state;
                    if (
                        !view.editable ||
                        !(selection instanceof TextSelection) ||
                        selection.empty ||
                        selection.$from.parent.type.spec.code
                    )
                        return false;
                    event.preventDefault();
                    view.dispatch(view.state.tr.setMeta(selectionMenu, "show"));
                    return true;
                },
            },
            handleKeyDown(view, event) {
                const { selection } = view.state;
                const { $from } = selection;
                if (
                    event.key === "Enter" &&
                    !event.isComposing &&
                    selection.empty &&
                    $from.parent.type.name === "codeBlock" &&
                    $from.parentOffset === $from.parent.content.size
                ) {
                    const fence = /(?:^|\n)```$/.exec($from.parent.textContent);
                    if (fence) {
                        const paragraph = view.state.schema.nodes.paragraph;
                        if (!paragraph) return false;
                        const transaction = view.state.tr.delete(
                            $from.pos - fence[0].length,
                            $from.pos,
                        );
                        const afterCode = transaction.mapping.map($from.after());
                        const next = transaction.doc.resolve(afterCode).nodeAfter;
                        if (next?.type !== paragraph || next.content.size) {
                            transaction.insert(afterCode, paragraph.create());
                        }
                        view.dispatch(
                            transaction
                                .setSelection(TextSelection.create(transaction.doc, afterCode + 1))
                                .scrollIntoView(),
                        );
                        return true;
                    }
                }
                if (event.key === "Escape" && !view.state.selection.empty) {
                    view.dispatch(view.state.tr.setMeta(selectionMenu, "hide"));
                    return true;
                }
                if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
                    if (
                        view.state.selection.empty &&
                        !view.state.selection.$from
                            .marks()
                            .some((mark) => mark.type.name === "link")
                    ) {
                        return false;
                    }
                    setLinkOpen(true);
                    return true;
                }
                return false;
            },
        },
        onUpdate: ({ editor }) => {
            const body = postContent(editor.getJSON());
            onChange((current) => replaceBody(current, body));
        },
    });

    useEffect(() => {
        editor?.setEditable(editable, false);
    }, [editor, editable]);

    useLayoutEffect(() => {
        if (!linkOpen && restoreFocus.current && editor) {
            restoreFocus.current = false;
            editor.view.focus();
        }
    }, [editor, linkOpen]);

    useLayoutEffect(() => {
        const layout = editorLayout.current;
        const bar = toolbar.current;
        if (!editor || !layout || !bar) return;

        const place = () => {
            const block = layout.querySelector(
                ".rich-editor__surface > .rich-editor__active-block",
            );
            const height = bar.offsetHeight;
            if (!block || !height) return;

            layout.style.setProperty("--block-toolbar-space", `${height}px`);
            const top = block.getBoundingClientRect().top - layout.getBoundingClientRect().top;
            bar.style.setProperty("--block-toolbar-top", `${top - height}px`);
            bar.style.visibility = "visible";
        };
        const sizes = new ResizeObserver(place);
        sizes.observe(layout);
        sizes.observe(bar);
        editor.on("transaction", place);
        place();
        return () => {
            sizes.disconnect();
            editor.off("transaction", place);
        };
    }, [editor]);

    if (!editor) return null;

    return (
        <div className="rich-editor">
            <ImageAttachments
                api={api}
                content={content}
                editable={editable}
                canUpload={canUpload}
                onChange={onChange}
                onUploadState={onUploadState}
            />
            <div className="rich-editor__document" ref={editorLayout}>
                <div
                    ref={toolbar}
                    className="rich-editor__toolbar"
                    role="group"
                    aria-label="Форматирование блока"
                >
                    <div className="rich-editor__text-tools">
                        <TextBlockTypes editor={editor} disabled={!editable} />
                        <div className="rich-editor__inline-tools">
                            <InlineControls
                                editor={editor}
                                disabled={!editable}
                                onLink={() => setLinkOpen(true)}
                            />
                        </div>
                    </div>
                    <BlockControls editor={editor} disabled={!editable} />
                </div>
                <EditorContent editor={editor} />
            </div>
            <div className="rich-editor__footer">
                <Button
                    disabled={!editable}
                    onMouseDown={(event) => event.preventDefault()}
                    onClick={() => insertTextBlock(editor)}
                >
                    <Plus size={16} aria-hidden />
                    Добавить блок
                </Button>
            </div>
            <BubbleMenu
                className="rich-editor__bubble"
                editor={editor}
                pluginKey={selectionMenu}
                options={{ placement: "top", offset: 8, flip: true, shift: { padding: 8 } }}
                updateDelay={0}
                shouldShow={({ view, state }) =>
                    editable &&
                    !linkOpen &&
                    view.hasFocus() &&
                    state.selection instanceof TextSelection &&
                    state.doc.textBetween(state.selection.from, state.selection.to).length > 0 &&
                    !state.selection.$from.parent.type.spec.code
                }
            >
                <div
                    className="rich-editor__selection"
                    role="group"
                    aria-label="Формат выделенного текста"
                >
                    <InlineControls
                        editor={editor}
                        disabled={!editable}
                        floating
                        onLink={() => setLinkOpen(true)}
                    />
                </div>
            </BubbleMenu>
            {linkOpen && (
                <LinkDialog
                    editor={editor}
                    onClose={() => {
                        restoreFocus.current = true;
                        setLinkOpen(false);
                    }}
                />
            )}
        </div>
    );
}

function LinkDialog({ editor, onClose }: { editor: Editor; onClose: () => void }) {
    const existing = editor.getAttributes("link").href as string | undefined;
    const [href, setHref] = useState(existing ?? "");
    const valid = safeLink(href.trim(), true);

    function save() {
        if (!valid) return;
        const command = editor.chain();
        if (editor.state.selection.empty) command.extendMarkRange("link");
        command
            .setLink({ href: href.trim() })
            .command(({ tr }) => {
                tr.setSelection(TextSelection.create(tr.doc, tr.selection.to));
                return true;
            })
            .run();
        onClose();
    }

    return (
        <Dialog title="Ссылка" onClose={onClose}>
            <Field label="Адрес ссылки">
                <input
                    autoFocus
                    type="url"
                    maxLength={2048}
                    value={href}
                    placeholder="https://"
                    onChange={(event) => setHref(event.target.value)}
                    onKeyDown={(event) => {
                        if (event.key !== "Enter") return;
                        event.preventDefault();
                        save();
                    }}
                />
            </Field>
            <div className="actions">
                <Button variant="primary" disabled={!valid} onClick={save}>
                    Сохранить
                </Button>
                {existing && (
                    <Button
                        variant="danger"
                        onClick={() => {
                            editor.commands.unsetLink();
                            onClose();
                        }}
                    >
                        Удалить ссылку
                    </Button>
                )}
                <Button onClick={onClose}>Отмена</Button>
            </div>
        </Dialog>
    );
}
