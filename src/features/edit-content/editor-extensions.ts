import { wrappingInputRule } from "@tiptap/core";
import { Blockquote } from "@tiptap/extension-blockquote";
import { Code } from "@tiptap/extension-code";
import { Heading } from "@tiptap/extension-heading";
import { ListItem, OrderedList } from "@tiptap/extension-list";
import { StarterKit } from "@tiptap/starter-kit";

import { safeLink } from "@/shared/lib";

import { ActiveBlock } from "./editor-blocks";
import { PostLink } from "./editor-nodes";

export const editorExtensions = [
    StarterKit.configure({
        blockquote: false,
        code: false,
        heading: false,
        listItem: false,
        orderedList: false,
        horizontalRule: false,
        trailingNode: false,
        link: {
            autolink: false,
            openOnClick: false,
            markdownLinks: true,
            isAllowedUri: (value) => Boolean(safeLink(value, true)),
        },
    }),
    ActiveBlock,
    Blockquote.extend({ content: "paragraph+" }),
    // Stored posts can combine inline code with other marks.
    Code.extend({ excludes: "" }),
    Heading.extend({ marks: "" }).configure({ levels: [2, 3, 4] }),
    ListItem.extend({ content: "paragraph" }),
    OrderedList.extend({
        addAttributes() {
            return {};
        },
        addInputRules() {
            return [wrappingInputRule({ find: /^\s*1\.\s$/, type: this.type })];
        },
        addProseMirrorPlugins() {
            return [];
        },
    }),
    PostLink,
];
