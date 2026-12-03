"""JSON representation of post content and conversions to domain objects."""

from typing import Annotated, Literal, Self

from pydantic import Field

from kop.application.dto.base import DTO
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
    Url,
)


_MAX_TEXT: int = 20_000
_MAX_SHORT: int = 500

ShortText = Annotated[str, Field(max_length=_MAX_SHORT)]


class TextSpanDTO(DTO):
    text: Annotated[str, Field(min_length=1, max_length=_MAX_TEXT)]
    bold: bool = False
    italic: bool = False
    code: bool = False
    link: str | None = None
    underline: bool = False
    strike: bool = False

    @classmethod
    def from_domain(cls, span: TextSpan) -> Self:
        return cls(
            text=span.text,
            bold=span.bold,
            italic=span.italic,
            code=span.code,
            link=span.link.value if span.link is not None else None,
            underline=span.underline,
            strike=span.strike,
        )

    def to_domain(self) -> TextSpan:
        link: Url | None = Url(value=self.link) if self.link is not None else None
        return TextSpan(
            text=self.text,
            bold=self.bold,
            italic=self.italic,
            code=self.code,
            link=link,
            underline=self.underline,
            strike=self.strike,
        )


Spans = Annotated[tuple[TextSpanDTO, ...], Field(min_length=1)]


class ParagraphBlockDTO(DTO):
    type: Literal["paragraph"] = "paragraph"
    spans: Spans


class HeadingBlockDTO(DTO):
    type: Literal["heading"] = "heading"
    text: ShortText
    level: Annotated[int, Field(ge=2, le=4)] = 2


class QuoteBlockDTO(DTO):
    type: Literal["quote"] = "quote"
    spans: Spans


class ListBlockDTO(DTO):
    type: Literal["list"] = "list"
    items: Annotated[tuple[Spans, ...], Field(min_length=1)]
    ordered: bool = False


class CodeBlockDTO(DTO):
    type: Literal["code"] = "code"
    code: Annotated[str, Field(min_length=1, max_length=_MAX_TEXT)]
    language: Annotated[str, Field(max_length=32)] | None = None


class ImageBlockDTO(DTO):
    type: Literal["image"] = "image"
    media_id: MediaId
    caption: ShortText | None = None
    alt: ShortText | None = None


class LinkBlockDTO(DTO):
    type: Literal["link"] = "link"
    url: str
    title: ShortText | None = None


ContentBlockDTO = Annotated[
    ParagraphBlockDTO
    | HeadingBlockDTO
    | QuoteBlockDTO
    | ListBlockDTO
    | CodeBlockDTO
    | ImageBlockDTO
    | LinkBlockDTO,
    Field(discriminator="type"),
]


class PostContentDTO(DTO):
    blocks: tuple[ContentBlockDTO, ...] = ()

    @classmethod
    def from_domain(cls, content: PostContent) -> Self:
        blocks: tuple[ContentBlockDTO, ...] = tuple(
            _block_from_domain(block) for block in content.blocks
        )
        return cls(blocks=blocks)

    def to_domain(self) -> PostContent:
        blocks: tuple[ContentBlock, ...] = tuple(_block_to_domain(block) for block in self.blocks)
        return PostContent(blocks=blocks)


def _spans(spans: tuple[TextSpanDTO, ...]) -> tuple[TextSpan, ...]:
    return tuple(span.to_domain() for span in spans)


def _spans_dto(spans: tuple[TextSpan, ...]) -> tuple[TextSpanDTO, ...]:
    return tuple(TextSpanDTO.from_domain(span) for span in spans)


def _block_to_domain(block: ContentBlockDTO) -> ContentBlock:  # noqa: PLR0911
    match block:
        case ParagraphBlockDTO():
            spans = _spans(block.spans)
            return ParagraphBlock(spans=spans)
        case HeadingBlockDTO():
            return HeadingBlock(text=block.text, level=block.level)
        case QuoteBlockDTO():
            spans = _spans(block.spans)
            return QuoteBlock(spans=spans)
        case ListBlockDTO():
            items: tuple[tuple[TextSpan, ...], ...] = tuple(_spans(item) for item in block.items)
            return ListBlock(items=items, ordered=block.ordered)
        case CodeBlockDTO():
            return CodeBlock(code=block.code, language=block.language)
        case ImageBlockDTO():
            return ImageBlock(media_id=block.media_id, caption=block.caption, alt=block.alt)
        case LinkBlockDTO():
            url = Url(value=block.url)
            return LinkBlock(url=url, title=block.title)


def _block_from_domain(block: ContentBlock) -> ContentBlockDTO:  # noqa: PLR0911
    match block:
        case ParagraphBlock():
            spans = _spans_dto(block.spans)
            return ParagraphBlockDTO(spans=spans)
        case HeadingBlock():
            return HeadingBlockDTO(text=block.text, level=block.level)
        case QuoteBlock():
            spans = _spans_dto(block.spans)
            return QuoteBlockDTO(spans=spans)
        case ListBlock():
            items: tuple[tuple[TextSpanDTO, ...], ...] = tuple(
                _spans_dto(item) for item in block.items
            )
            return ListBlockDTO(items=items, ordered=block.ordered)
        case CodeBlock():
            return CodeBlockDTO(code=block.code, language=block.language)
        case ImageBlock():
            return ImageBlockDTO(media_id=block.media_id, caption=block.caption, alt=block.alt)
        case LinkBlock():
            return LinkBlockDTO(url=block.url.value, title=block.title)
