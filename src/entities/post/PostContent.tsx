import { Fragment } from "react";
import type { ReactNode } from "react";

import { safeLink } from "@/shared/lib";
import type { ContentBlock, PostContentData, TextSpan } from "./model";
import { PostGallery } from "./PostGallery";

import "./content.css";

function TextRuns({ spans }: { spans: TextSpan[] }) {
    return spans.map((span, index) => {
        let text: ReactNode = span.text;
        if (span.code) text = <code>{text}</code>;
        if (span.bold) text = <strong>{text}</strong>;
        if (span.italic) text = <em>{text}</em>;
        if (span.underline) text = <u>{text}</u>;
        if (span.strike) text = <s>{text}</s>;
        const href = span.link ? safeLink(span.link, true) : null;
        return <Fragment key={index}>{href ? <a href={href}>{text}</a> : text}</Fragment>;
    });
}

function Block({ block }: { block: Exclude<ContentBlock, { type: "image" }> }) {
    switch (block.type) {
        case "paragraph":
            return (
                <p>
                    <TextRuns spans={block.spans} />
                </p>
            );
        case "quote":
            return (
                <blockquote>
                    <TextRuns spans={block.spans} />
                </blockquote>
            );
        case "heading": {
            const Heading = `h${block.level}` as const;
            return <Heading>{block.text}</Heading>;
        }
        case "list": {
            const List = block.ordered ? "ol" : "ul";
            return (
                <List>
                    {block.items.map((item, index) => (
                        <li key={index}>
                            <TextRuns spans={item} />
                        </li>
                    ))}
                </List>
            );
        }
        case "code":
            return (
                <pre>
                    <code>{block.code}</code>
                </pre>
            );
        case "link": {
            const href = safeLink(block.url, true);
            return (
                <p>{href ? <a href={href}>{block.title || href}</a> : block.title || block.url}</p>
            );
        }
    }
}

export function PostContent({ content }: { content: PostContentData }) {
    const images = content.blocks.filter((block) => block.type === "image");
    const body = content.blocks.filter((block) => block.type !== "image");
    return (
        <>
            <PostGallery images={images} />
            {body.length > 0 && (
                <div className="post-content">
                    {body.map((block, index) => (
                        <Block key={index} block={block} />
                    ))}
                </div>
            )}
        </>
    );
}
