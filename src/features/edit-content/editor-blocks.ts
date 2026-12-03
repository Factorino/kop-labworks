import { Extension } from "@tiptap/core";
import type { Editor } from "@tiptap/core";
import { Plugin, TextSelection } from "@tiptap/pm/state";
import type { EditorState } from "@tiptap/pm/state";
import { Decoration, DecorationSet } from "@tiptap/pm/view";

export const ActiveBlock = Extension.create({
    name: "activePostBlock",

    addProseMirrorPlugins() {
        return [
            new Plugin({
                props: {
                    decorations(state) {
                        const block = activeBlock(state);
                        return block
                            ? DecorationSet.create(state.doc, [
                                  Decoration.node(block.pos, block.pos + block.node.nodeSize, {
                                      class: "rich-editor__active-block",
                                  }),
                              ])
                            : null;
                    },
                },
            }),
        ];
    },
});

export function activeBlock(state: EditorState) {
    const { $anchor } = state.selection;
    if ($anchor.depth) return { pos: $anchor.before(1), node: $anchor.node(1) };
    if ($anchor.nodeAfter) return { pos: $anchor.pos, node: $anchor.nodeAfter };
    const node = $anchor.nodeBefore;
    return node ? { pos: $anchor.pos - node.nodeSize, node } : null;
}

export function changeTextBlock(editor: Editor, level: 0 | 2 | 3) {
    const { state, view } = editor;
    const block = activeBlock(state);
    if (!block || !["paragraph", "heading"].includes(block.node.type.name)) return;
    const type = state.schema.nodes[level ? "heading" : "paragraph"];
    if (!type) return;

    const { pos, node } = block;
    view.dispatch(state.tr.setBlockType(pos, pos + node.nodeSize, type, level ? { level } : null));
}

export function insertTextBlock(editor: Editor) {
    const { state, view } = editor;
    const block = activeBlock(state);
    const paragraph = state.schema.nodes.paragraph;
    if (!paragraph) return;

    const pos = block ? block.pos + block.node.nodeSize : state.doc.content.size;
    const transaction = state.tr.insert(pos, paragraph.create());
    transaction.setSelection(TextSelection.create(transaction.doc, pos + 1)).scrollIntoView();
    view.dispatch(transaction);
    editor.commands.focus();
}
