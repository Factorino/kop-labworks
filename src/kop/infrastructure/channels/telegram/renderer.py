"""Render Telegram HTML and apply limits to the visible text after parsing."""

from dataclasses import dataclass
from html import escape, unescape
import re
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


TEXT_LIMIT: Final[int] = 4096
CAPTION_LIMIT: Final[int] = 1024

_BLOCK_SEPARATOR: Final[str] = "\n\n"
_LANGUAGE: Final[re.Pattern[str]] = re.compile(r"^[a-z0-9+#-]{1,32}$")


@dataclass(frozen=True, slots=True)
class TextMessage:
    html: str


@dataclass(frozen=True, slots=True)
class PhotoMessage:
    media_id: MediaId
    caption_html: str | None


type TelegramMessage = TextMessage | PhotoMessage


# Markup plus its visible length: Telegram limits the latter.
@dataclass(frozen=True, slots=True)
class _Fragment:
    html: str
    length: int


def render_post(title: str, content: PostContent) -> list[TelegramMessage]:
    """Render a single image as a photo with a caption when the text fits.

    Otherwise send text split at block boundaries, then the photos in order.
    """
    fragments: list[_Fragment] = [_bold(title)]
    photos: list[PhotoMessage] = []
    for block in content.blocks:
        if isinstance(block, ImageBlock):
            photos.append(PhotoMessage(block.media_id, _caption(block.caption)))
        else:
            fragments.append(_render_block(block))

    text_length: int = _joined_length(fragments)
    if len(photos) == 1 and text_length <= CAPTION_LIMIT:
        return [PhotoMessage(photos[0].media_id, _join(fragments))]

    texts: list[TelegramMessage] = [TextMessage(html) for html in _pack(fragments, TEXT_LIMIT)]
    return [*texts, *photos]


def message_shape(messages: list[TelegramMessage]) -> list[str]:
    """Return the message kinds and photo IDs that must match for an in-place edit."""
    return [
        f"photo:{message.media_id}" if isinstance(message, PhotoMessage) else "text"
        for message in messages
    ]


def _render_block(block: ContentBlock) -> _Fragment:  # noqa: PLR0911 — one branch per kind.
    match block:
        case ParagraphBlock(spans=spans):
            return _spans(spans)
        case HeadingBlock(text=text):
            return _bold(text)
        case QuoteBlock(spans=spans):
            inner: _Fragment = _spans(spans)
            return _Fragment(f"<blockquote>{inner.html}</blockquote>", inner.length)
        case ListBlock(items=items, ordered=ordered):
            lines: list[_Fragment] = []
            for number, item in enumerate(items, start=1):
                marker: str = f"{number}. " if ordered else "• "
                body: _Fragment = _spans(item)
                lines.append(_Fragment(escape(marker) + body.html, len(marker) + body.length))
            return _Fragment(
                "\n".join(line.html for line in lines),
                sum(line.length for line in lines) + len(lines) - 1,
            )
        case CodeBlock(code=code, language=language):
            attribute: str = (
                f' class="language-{language}"' if language and _LANGUAGE.match(language) else ""
            )
            return _Fragment(f"<pre><code{attribute}>{escape(code)}</code></pre>", len(code))
        case LinkBlock(url=url, title=link_title):
            label: str = link_title or url.value
            return _Fragment(f'<a href="{escape(url.value)}">{escape(label)}</a>', len(label))
        case ImageBlock():
            return _Fragment("", 0)


def _spans(spans: tuple[TextSpan, ...]) -> _Fragment:
    parts: list[str] = []
    length: int = 0
    for span in spans:
        html: str = escape(span.text)
        if span.code:
            html = f"<code>{html}</code>"
        if span.bold:
            html = f"<b>{html}</b>"
        if span.italic:
            html = f"<i>{html}</i>"
        if span.link is not None:
            html = f'<a href="{escape(span.link.value)}">{html}</a>'
        parts.append(html)
        length += len(span.text)
    return _Fragment("".join(parts), length)


def _bold(text: str) -> _Fragment:
    return _Fragment(f"<b>{escape(text)}</b>", len(text))


def _caption(caption: str | None) -> str | None:
    if not caption:
        return None
    return escape(caption[:CAPTION_LIMIT])


def _join(fragments: list[_Fragment]) -> str:
    return _BLOCK_SEPARATOR.join(fragment.html for fragment in fragments if fragment.length)


def _joined_length(fragments: list[_Fragment]) -> int:
    present: list[_Fragment] = [fragment for fragment in fragments if fragment.length]
    return sum(fragment.length for fragment in present) + len(_BLOCK_SEPARATOR) * max(
        0,
        len(present) - 1,
    )


def _pack(fragments: list[_Fragment], limit: int) -> list[str]:
    messages: list[str] = []
    current: list[_Fragment] = []

    for fragment in fragments:
        if not fragment.length:
            continue
        for piece in _fit(fragment, limit):
            if current and _joined_length([*current, piece]) > limit:
                messages.append(_join(current))
                current = []
            current.append(piece)

    if current:
        messages.append(_join(current))
    return messages


def _fit(fragment: _Fragment, limit: int) -> list[_Fragment]:
    """Split an oversized block as plain text to avoid unclosed HTML tags."""
    if fragment.length <= limit:
        return [fragment]

    plain: str = unescape(re.sub(r"<[^>]+>", "", fragment.html))

    pieces: list[_Fragment] = []
    while plain:
        cut: int = _cut_point(plain, limit)
        chunk: str = plain[:cut].rstrip()
        if chunk:
            pieces.append(_Fragment(escape(chunk), len(chunk)))
        plain = plain[cut:].lstrip()
    return pieces


def _cut_point(text: str, limit: int) -> int:
    if len(text) <= limit:
        return len(text)
    for separator in ("\n", " "):
        position: int = text.rfind(separator, limit // 2, limit)
        if position > 0:
            return position
    return limit
