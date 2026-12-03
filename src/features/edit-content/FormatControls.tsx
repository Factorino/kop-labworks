import type { ChainedCommands, Editor } from "@tiptap/core";
import { useEditorState } from "@tiptap/react";
import {
    Bold,
    Code,
    CodeXml,
    Heading2,
    Heading3,
    Italic,
    Link2,
    List,
    ListOrdered,
    Pilcrow,
    Quote,
    Strikethrough,
    Underline,
} from "lucide-react";
import { useId } from "react";

import { IconButton, Tooltip } from "@/shared/ui";

import { activeBlock, changeTextBlock } from "./editor-blocks";

const marks = [
    { type: "bold", label: "Жирный", Icon: Bold },
    { type: "italic", label: "Курсив", Icon: Italic },
    { type: "underline", label: "Подчеркнуть", Icon: Underline },
    { type: "strike", label: "Зачеркнуть", Icon: Strikethrough },
    { type: "code", label: "Код в строке", Icon: Code },
] as const;

const quote = {
    type: "blockquote",
    label: "Цитата",
    Icon: Quote,
    toggle: (commands: ChainedCommands) => commands.toggleBlockquote().run(),
};

const textTypes = [
    { level: 0, label: "Текст", Icon: Pilcrow },
    { level: 2, label: "Заголовок 2", Icon: Heading2 },
    { level: 3, label: "Заголовок 3", Icon: Heading3 },
] as const;

export function TextBlockTypes({ editor, disabled }: { editor: Editor; disabled: boolean }) {
    const name = useId();
    const level = useEditorState({
        editor,
        selector: ({ editor }) => {
            const node = activeBlock(editor.state)?.node;
            if (node?.type.name === "paragraph") return 0;
            if (node?.type.name === "heading") return node.attrs.level as number;
            return null;
        },
    });

    return (
        <div className="rich-editor__text-types" role="radiogroup" aria-label="Тип блока">
            {textTypes.map(({ level: option, label, Icon }) => (
                <Tooltip key={option} label={label}>
                    <label className="button button--quiet icon-button rich-editor__button rich-editor__type">
                        <input
                            className="visually-hidden"
                            type="radio"
                            name={name}
                            aria-label={label}
                            checked={level === option}
                            disabled={disabled || level === null}
                            onChange={() => changeTextBlock(editor, option)}
                            onClick={(event) => {
                                if (event.detail > 0) editor.commands.focus();
                            }}
                        />
                        <Icon size={18} aria-hidden />
                    </label>
                </Tooltip>
            ))}
        </div>
    );
}

export function InlineControls({
    editor,
    disabled,
    floating = false,
    onLink,
}: {
    editor: Editor;
    disabled: boolean;
    floating?: boolean;
    onLink: () => void;
}) {
    const format = useEditorState({
        editor,
        selector: ({ editor }) => ({
            marks: marks.map(({ type }) => ({
                active: editor.isActive(type),
                allowed: editor.can().toggleMark(type),
            })),
            link: editor.isActive("link"),
            linkAllowed:
                editor.isActive("link") ||
                (!editor.state.selection.empty && editor.can().setMark("link")),
            quote: editor.isActive(quote.type),
            quoteAllowed: floating && quote.toggle(editor.can().chain()),
        }),
    });

    return (
        <div className="rich-editor__controls">
            {marks.map(({ type, label, Icon }, index) => (
                <IconButton
                    key={type}
                    className="rich-editor__button"
                    label={label}
                    aria-pressed={format.marks[index]?.active ?? false}
                    disabled={disabled || !format.marks[index]?.allowed}
                    tabIndex={floating ? -1 : undefined}
                    onMouseDown={(event) => event.preventDefault()}
                    onClick={() => editor.chain().focus().toggleMark(type).run()}
                >
                    <Icon size={18} aria-hidden />
                </IconButton>
            ))}
            <IconButton
                className="rich-editor__button"
                label="Ссылка"
                aria-pressed={format.link}
                aria-haspopup="dialog"
                disabled={disabled || !format.linkAllowed}
                tabIndex={floating ? -1 : undefined}
                onMouseDown={(event) => event.preventDefault()}
                onClick={onLink}
            >
                <Link2 size={18} aria-hidden />
            </IconButton>
            {floating && (
                <IconButton
                    className="rich-editor__button"
                    label={quote.label}
                    aria-pressed={format.quote}
                    disabled={disabled || !format.quoteAllowed}
                    tabIndex={-1}
                    onMouseDown={(event) => event.preventDefault()}
                    onClick={() => quote.toggle(editor.chain().focus())}
                >
                    <Quote size={18} aria-hidden />
                </IconButton>
            )}
        </div>
    );
}

const blocks = [
    quote,
    {
        type: "bulletList",
        label: "Маркированный список",
        Icon: List,
        toggle: (commands: ChainedCommands) => commands.toggleBulletList().run(),
    },
    {
        type: "orderedList",
        label: "Нумерованный список",
        Icon: ListOrdered,
        toggle: (commands: ChainedCommands) => commands.toggleOrderedList().run(),
    },
    {
        type: "codeBlock",
        label: "Блок кода",
        Icon: CodeXml,
        toggle: (commands: ChainedCommands) => commands.toggleCodeBlock().run(),
    },
] as const;

export function BlockControls({ editor, disabled }: { editor: Editor; disabled: boolean }) {
    const block = useEditorState({
        editor,
        selector: ({ editor }) => ({
            active: blocks.map(({ type }) => editor.isActive(type)),
            allowed: blocks.map(({ toggle }) => toggle(editor.can().chain())),
            code: editor.isActive("codeBlock"),
            language: editor.getAttributes("codeBlock").language ?? "",
        }),
    });

    return (
        <div className="rich-editor__controls">
            {blocks.map(({ type, label, Icon, toggle }, index) => (
                <IconButton
                    key={type}
                    className="rich-editor__button"
                    label={label}
                    aria-pressed={block.active[index] ?? false}
                    disabled={disabled || !block.allowed[index]}
                    onMouseDown={(event) => event.preventDefault()}
                    onClick={() => toggle(editor.chain().focus())}
                >
                    <Icon size={18} aria-hidden />
                </IconButton>
            ))}
            {block.code && (
                <input
                    className="rich-editor__language"
                    aria-label="Язык кода"
                    placeholder="Язык кода"
                    maxLength={32}
                    disabled={disabled}
                    value={block.language}
                    onChange={(event) =>
                        editor.commands.updateAttributes("codeBlock", {
                            language: event.target.value,
                        })
                    }
                    onKeyDown={(event) => {
                        if (event.key === "Enter") event.preventDefault();
                    }}
                />
            )}
        </div>
    );
}
