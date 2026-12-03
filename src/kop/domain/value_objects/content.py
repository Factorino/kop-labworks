from typing import ClassVar, Final, override
from urllib.parse import SplitResult, urlsplit

from kop.domain.errors.common import ValidationError
from kop.domain.identifiers import MediaId
from kop.domain.value_objects.base import ValueObject, value_object


type ContentBlock = (
    ParagraphBlock | HeadingBlock | QuoteBlock | ListBlock | CodeBlock | ImageBlock | LinkBlock
)


@value_object
class Url(ValueObject):
    _MAX_LENGTH: ClassVar[int] = 2048
    _SCHEMES: ClassVar[frozenset[str]] = frozenset({"http", "https", "mailto"})
    _SCHEMES_WITHOUT_HOST: ClassVar[frozenset[str]] = frozenset({"mailto"})

    value: str

    @override
    def _normalize(self) -> None:
        self._set("value", self.value.strip())

    @override
    def _validate(self) -> None:
        self._validate_length()
        self._validate_structure(urlsplit(self.value))

    def _validate_length(self) -> None:
        if len(self.value) > self._MAX_LENGTH:
            raise ValidationError(
                subject=self._type_name,
                reason=f"must not exceed {self._MAX_LENGTH} characters",
            )

    def _validate_structure(self, parts: SplitResult) -> None:
        scheme: str = parts.scheme.lower()
        if scheme not in self._SCHEMES:
            raise ValidationError(
                subject=self._type_name,
                reason=f"must use one of the schemes: {', '.join(sorted(self._SCHEMES))}",
            )
        if scheme not in self._SCHEMES_WITHOUT_HOST and not parts.netloc:
            raise ValidationError(subject=self._type_name, reason="must be an absolute URL")


@value_object
class TextSpan(ValueObject):
    text: str
    bold: bool = False
    italic: bool = False
    code: bool = False
    link: Url | None = None
    underline: bool = False
    strike: bool = False

    @override
    def _validate(self) -> None:
        if not self.text:
            raise ValidationError(subject=self._type_name, reason="a span must not be empty")


@value_object
class ParagraphBlock(ValueObject):
    spans: tuple[TextSpan, ...]

    @override
    def _validate(self) -> None:
        if not self.spans:
            raise ValidationError(subject=self._type_name, reason="must contain text")


@value_object
class HeadingBlock(ValueObject):
    _MIN_LEVEL: ClassVar[int] = 2
    _MAX_LEVEL: ClassVar[int] = 4

    text: str
    level: int = 2

    @override
    def _normalize(self) -> None:
        self._set("text", self.text.strip())

    @override
    def _validate(self) -> None:
        if not self.text:
            raise ValidationError(subject=self._type_name, reason="must not be empty")
        if not self._MIN_LEVEL <= self.level <= self._MAX_LEVEL:
            raise ValidationError(
                subject=self._type_name,
                reason=f"level must be between {self._MIN_LEVEL} and {self._MAX_LEVEL}",
            )


@value_object
class QuoteBlock(ValueObject):
    spans: tuple[TextSpan, ...]

    @override
    def _validate(self) -> None:
        if not self.spans:
            raise ValidationError(subject=self._type_name, reason="must contain text")


@value_object
class ListBlock(ValueObject):
    items: tuple[tuple[TextSpan, ...], ...]
    ordered: bool = False

    @override
    def _validate(self) -> None:
        if not self.items:
            raise ValidationError(subject=self._type_name, reason="must contain at least one item")
        if any(not item for item in self.items):
            raise ValidationError(subject=self._type_name, reason="an item must contain text")


@value_object
class CodeBlock(ValueObject):
    code: str
    language: str | None = None

    @override
    def _validate(self) -> None:
        if not self.code.strip():
            raise ValidationError(subject=self._type_name, reason="must not be empty")


@value_object
class ImageBlock(ValueObject):
    media_id: MediaId
    caption: str | None = None
    alt: str | None = None


@value_object
class LinkBlock(ValueObject):
    url: Url
    title: str | None = None


@value_object
class PostContent(ValueObject):
    _MAX_BLOCKS: ClassVar[int] = 1000
    _MAX_TEXT_LENGTH: ClassVar[int] = 100_000
    _EXCERPT_LENGTH: ClassVar[int] = 280

    blocks: tuple[ContentBlock, ...] = ()

    @property
    def is_empty(self) -> bool:
        return not self.blocks

    @property
    def media_ids(self) -> frozenset[MediaId]:
        return frozenset(block.media_id for block in self.blocks if isinstance(block, ImageBlock))

    @property
    def plain_text(self) -> str:
        return "\n\n".join(text for block in self.blocks if (text := _block_text(block)))

    @property
    def excerpt(self) -> str:
        text: str = " ".join(self.plain_text.split())
        if len(text) <= self._EXCERPT_LENGTH:
            return text
        cut: str = text[: self._EXCERPT_LENGTH - len(_ELLIPSIS)]
        # Cut at a word boundary when one exists in the second half.
        head, _, _ = cut.rpartition(" ")
        return (head if len(head) > len(cut) // 2 else cut).rstrip(" ,.;:") + _ELLIPSIS

    @override
    def _validate(self) -> None:
        self._validate_block_count()
        self._validate_text_length()

    def _validate_block_count(self) -> None:
        if len(self.blocks) > self._MAX_BLOCKS:
            raise ValidationError(
                subject=self._type_name,
                reason=f"must not have more than {self._MAX_BLOCKS} blocks",
            )

    def _validate_text_length(self) -> None:
        if len(self.plain_text) > self._MAX_TEXT_LENGTH:
            raise ValidationError(
                subject=self._type_name,
                reason=f"must not exceed {self._MAX_TEXT_LENGTH} characters of text",
            )


_ELLIPSIS: Final[str] = "…"


def _block_text(block: ContentBlock) -> str:
    match block:
        case ParagraphBlock(spans=spans) | QuoteBlock(spans=spans):
            return _spans_text(spans)
        case HeadingBlock(text=text):
            return text
        case ListBlock(items=items):
            return "\n".join(_spans_text(item) for item in items)
        case CodeBlock(code=code):
            return code
        case ImageBlock(caption=caption):
            return caption or ""
        case LinkBlock(url=url, title=title):
            return title or url.value


def _spans_text(spans: tuple[TextSpan, ...]) -> str:
    return "".join(span.text for span in spans)
