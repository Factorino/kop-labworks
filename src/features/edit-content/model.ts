import type { JSONContent } from "@tiptap/core";

import type { ContentBlock, PostContentData, TextSpan } from "@/entities/post";
import { safeLink } from "@/shared/lib";

const inlineStyles = ["bold", "italic", "underline", "strike", "code"] as const;
const spanLimit = 20_000;

export function editorDocument(content: PostContentData): JSONContent {
    const body = content.blocks.filter((block) => block.type !== "image");
    return {
        type: "doc",
        content: body.length ? body.map(editorBlock) : [{ type: "paragraph" }],
    };
}

export function replaceBody(content: PostContentData, body: PostContentData): PostContentData {
    const text = body.blocks.values();
    const blocks: ContentBlock[] = [];
    for (const block of content.blocks) {
        if (block.type === "image") {
            blocks.push(block);
        } else {
            const next = text.next();
            if (!next.done) blocks.push(next.value);
        }
    }
    return { blocks: [...blocks, ...text] };
}

export function postContent(document: JSONContent): PostContentData {
    return {
        blocks: (document.content ?? []).flatMap((node) => {
            const block = savedBlock(node);
            return block ? [block] : [];
        }),
    };
}

export function hasInvalidLinks(content: PostContentData) {
    return content.blocks.some((block) => {
        if (block.type === "link") return !safeLink(block.url.trim(), true);
        if (block.type === "list") return block.items.some(spansHaveInvalidLinks);
        if ("spans" in block) return spansHaveInvalidLinks(block.spans);
        return false;
    });
}

function spansHaveInvalidLinks(spans: TextSpan[]) {
    return spans.some(({ link }) => link && !safeLink(link.trim(), true));
}

function editorBlock(block: Exclude<ContentBlock, { type: "image" }>): JSONContent {
    switch (block.type) {
        case "paragraph":
            return paragraph(block.spans);
        case "quote":
            return { type: "blockquote", content: [paragraph(block.spans)] };
        case "heading":
            return {
                type: "heading",
                attrs: { level: block.level },
                content: inlineNodes([{ text: block.text }]),
            };
        case "list":
            return {
                type: block.ordered ? "orderedList" : "bulletList",
                content: block.items.map((item) => ({
                    type: "listItem",
                    content: [paragraph(item)],
                })),
            };
        case "code":
            return {
                type: "codeBlock",
                attrs: { language: block.language || null },
                content: block.code ? [{ type: "text", text: block.code }] : [],
            };
        case "link":
            return { type: "postLink", attrs: { url: block.url, title: block.title } };
    }
}

function paragraph(spans: TextSpan[]): JSONContent {
    return { type: "paragraph", content: inlineNodes(spans) };
}

function inlineNodes(spans: TextSpan[]): JSONContent[] {
    return spans.flatMap((span) => {
        const marks: NonNullable<JSONContent["marks"]> = inlineStyles
            .filter((style) => span[style])
            .map((type) => ({ type }));
        if (span.link) marks.push({ type: "link", attrs: { href: span.link } });

        const nodes: JSONContent[] = [];
        span.text.split("\n").forEach((line, index) => {
            if (index) nodes.push({ type: "hardBreak", marks });
            if (line) nodes.push({ type: "text", text: line, marks });
        });
        return nodes;
    });
}

function savedBlock(node: JSONContent): ContentBlock | undefined {
    switch (node.type) {
        case "paragraph": {
            const spans = savedSpans(node.content);
            if (spans.length) return { type: "paragraph", spans };
            break;
        }
        case "blockquote": {
            const spans = (node.content ?? []).flatMap((child, index) => {
                const line = savedSpans(child.content);
                return index ? [{ text: "\n\n" }, ...line] : line;
            });
            if (spans.some(({ text }) => text.trim())) return { type: "quote", spans };
            break;
        }
        case "heading": {
            const text = savedSpans(node.content)
                .map((span) => span.text)
                .join("");
            const level = node.attrs?.level;
            if (text.trim() && (level === 2 || level === 3 || level === 4)) {
                return { type: "heading", text, level };
            }
            break;
        }
        case "orderedList":
        case "bulletList": {
            const items = (node.content ?? [])
                .map((item) => savedSpans(item.content?.[0]?.content))
                .filter((spans) => spans.length);
            if (items.length) return { type: "list", ordered: node.type === "orderedList", items };
            break;
        }
        case "codeBlock": {
            const code = (node.content ?? []).map((part) => part.text ?? "").join("");
            if (code.trim())
                return { type: "code", code, language: textAttribute(node, "language") };
            break;
        }
        case "postLink": {
            const url = textAttribute(node, "url")?.trim();
            if (url) return { type: "link", url, title: textAttribute(node, "title") };
            break;
        }
    }
}

function savedSpans(nodes: JSONContent[] = []): TextSpan[] {
    return nodes.flatMap((node) => {
        const text = node.type === "hardBreak" ? "\n" : node.text;
        if (!text) return [];

        const format: Omit<TextSpan, "text"> = {};
        for (const mark of node.marks ?? []) {
            if (mark.type === "link") {
                format.link = textAttribute(mark, "href");
            } else {
                const style = inlineStyles.find((value) => value === mark.type);
                if (style) format[style] = true;
            }
        }

        if (text.length <= spanLimit) return [{ text, ...format }];
        const letters = Array.from(text);
        const spans: TextSpan[] = [];
        for (let offset = 0; offset < letters.length; offset += spanLimit) {
            spans.push({ text: letters.slice(offset, offset + spanLimit).join(""), ...format });
        }
        return spans;
    });
}

function textAttribute(node: { attrs?: Record<string, unknown> | undefined }, name: string) {
    const value = node.attrs?.[name];
    return typeof value === "string" && value ? value : null;
}
