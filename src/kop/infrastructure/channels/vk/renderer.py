from dataclasses import dataclass
from typing import Final

from kop.domain.identifiers import MediaId
from kop.domain.value_objects.content import (
    CodeBlock,
    ContentBlock,
    HeadingBlock,
    ImageBlock,
    LinkBlock,
    ListBlock,
    ParagraphBlock,
    PostContent,
    QuoteBlock,
    TextSpan,
)


TEXT_LIMIT: Final[int] = 15_000
ATTACHMENT_LIMIT: Final[int] = 10

_BLOCK_SEPARATOR: Final[str] = "\n\n"


@dataclass(frozen=True, slots=True)
class VkImage:
    media_id: MediaId
    caption: str | None


@dataclass(frozen=True, slots=True)
class VkPost:
    text: str
    images: tuple[VkImage, ...]


def render_post(title: str, content: PostContent) -> VkPost:
    """Render plain text, retain URLs next to their labels, and attach images in order."""
    parts: list[str] = [title]
    images: list[VkImage] = []
    for block in content.blocks:
        if isinstance(block, ImageBlock):
            images.append(VkImage(block.media_id, block.caption or block.alt))
        elif text := _render_block(block):
            parts.append(text)
    return VkPost(text=_BLOCK_SEPARATOR.join(parts), images=tuple(images))


def _render_block(block: ContentBlock) -> str:  # noqa: PLR0911 — one branch per kind.
    match block:
        case ParagraphBlock(spans=spans):
            return _spans(spans)
        case HeadingBlock(text=text):
            return text.upper()
        case QuoteBlock(spans=spans):
            return f"«{_spans(spans)}»"
        case ListBlock(items=items, ordered=ordered):
            return "\n".join(
                f"{number}. {_spans(item)}" if ordered else f"• {_spans(item)}"
                for number, item in enumerate(items, start=1)
            )
        case CodeBlock(code=code):
            return code
        case LinkBlock(url=url, title=link_title):
            return f"{link_title}: {url.value}" if link_title else url.value
        case ImageBlock():
            return ""


def _spans(spans: tuple[TextSpan, ...]) -> str:
    return "".join(_span(span) for span in spans)


def _span(span: TextSpan) -> str:
    if span.link is None or span.text == span.link.value:
        return span.text
    return f"{span.text} ({span.link.value})"
