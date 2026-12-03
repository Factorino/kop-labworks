import { Node } from "@tiptap/core";
import { NodeViewWrapper, ReactNodeViewRenderer, type NodeViewProps } from "@tiptap/react";

import { safeLink } from "@/shared/lib";
import { Button, Field } from "@/shared/ui";

export const PostLink = Node.create({
    name: "postLink",
    group: "block",
    atom: true,
    draggable: true,

    addAttributes() {
        return {
            url: dataAttribute("url", "data-post-link"),
            title: dataAttribute("title", "data-title"),
        };
    },

    parseHTML() {
        return [{ tag: "div[data-post-link]" }];
    },

    renderHTML({ HTMLAttributes }) {
        const url = (HTMLAttributes["data-post-link"] ?? "") as string;
        const href = safeLink(url, true);
        const title = HTMLAttributes["data-title"] || url;
        return ["div", HTMLAttributes, href ? ["a", { href }, title] : title];
    },

    addNodeView() {
        return ReactNodeViewRenderer(LinkView);
    },
});

function dataAttribute(key: string, name: string) {
    return {
        default: null,
        parseHTML: (element: HTMLElement) => element.getAttribute(name),
        renderHTML: (attrs: Record<string, unknown>) => {
            const value = attrs[key];
            return value ? { [name]: value } : {};
        },
    };
}

function LinkView({ node, updateAttributes, deleteNode }: NodeViewProps) {
    const { url, title } = node.attrs;
    return (
        <NodeViewWrapper className="rich-editor__attachment" contentEditable={false}>
            <details>
                <summary>{title || url || "Ссылка"}</summary>
                <div className="compact-stack">
                    <Field label="Название ссылки">
                        <input
                            maxLength={500}
                            value={title ?? ""}
                            onChange={(event) => updateAttributes({ title: event.target.value })}
                        />
                    </Field>
                    <Field label="Адрес ссылки">
                        <input
                            type="url"
                            maxLength={2048}
                            value={url ?? ""}
                            onChange={(event) => updateAttributes({ url: event.target.value })}
                        />
                    </Field>
                    <Button variant="danger" onClick={deleteNode}>
                        Удалить ссылку
                    </Button>
                </div>
            </details>
        </NodeViewWrapper>
    );
}
