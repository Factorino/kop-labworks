# --- UNIT: Post content, media references, titles and slugs -----------------

from collections.abc import Callable
from datetime import datetime
from typing import Final
from uuid import uuid4

import pytest

from kop.domain.entities.media_asset import MediaAsset, MediaId, StorageKey
from kop.domain.entities.user import UserId
from kop.domain.enums.image_format import ImageFormat
from kop.domain.errors.common import ValidationError
from kop.domain.value_objects.base import ValueObject
from kop.domain.value_objects.content import (
    CodeBlock,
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
from kop.domain.value_objects.post_title import PostTitle
from kop.domain.value_objects.slug import Slug


_HEADING: Final[str] = "Heading"
_PADDED_HEADING: Final[str] = f" {_HEADING} "
_HEADING_LEVEL: Final[int] = 3
_TEXT: Final[str] = "Text"
_ITALIC_FRAGMENT: Final[str] = " fragment"
_SECOND_ITEM: Final[str] = "Second"
_CODE: Final[str] = " code "
_CODE_LANGUAGE: Final[str] = "text"
_IMAGE_CAPTION: Final[str] = "Caption"
_POST_URL: Final[str] = "https://example.org/post"
_PADDED_POST_URL: Final[str] = f" {_POST_URL} "
_AUTHOR_URL: Final[str] = "mailto:author@example.org"
_AUTHOR_LINK_TITLE: Final[str] = "Author"
_EXPECTED_PLAIN_TEXT: Final[str] = (
    f"{_HEADING}\n\n{_TEXT}{_ITALIC_FRAGMENT}\n\n{_TEXT}\n\n{_TEXT}\n{_SECOND_ITEM}\n\n{_CODE}"
    f"\n\n{_IMAGE_CAPTION}\n\n{_POST_URL}\n\n{_AUTHOR_LINK_TITLE}"
)
_EXPECTED_EXCERPT: Final[str] = (
    f"{_HEADING} {_TEXT}{_ITALIC_FRAGMENT} {_TEXT} {_TEXT} {_SECOND_ITEM} "
    f"{_CODE.strip()} {_IMAGE_CAPTION} {_POST_URL} {_AUTHOR_LINK_TITLE}"
)

_IMAGE_KEY: Final[StorageKey] = StorageKey("image.jpg")
_IMAGE_SIZE_BYTES: Final[int] = 1024
_IMAGE_WIDTH: Final[int] = 640
_IMAGE_HEIGHT: Final[int] = 480
_IMAGE_CHECKSUM: Final[bytes] = b"checksum"
_JPEG_MIME_TYPE: Final[str] = "image/jpeg"
_JPEG_EXTENSION: Final[str] = "jpg"

_MAX_BLOCKS: Final[int] = 1000
_MAX_TEXT_LENGTH: Final[int] = 100_000
_EXCESS_BLOCK_COUNT: Final[int] = _MAX_BLOCKS + 1
_EXCESS_TEXT_LENGTH: Final[int] = _MAX_TEXT_LENGTH + 1
_MAX_URL_LENGTH: Final[int] = 2048
_MAX_TITLE_LENGTH: Final[int] = 200
_MAX_SLUG_LENGTH: Final[int] = 120
_BLOCK_LIMIT_ERROR: Final[str] = f"{_MAX_BLOCKS} blocks"
_TEXT_LIMIT_ERROR: Final[str] = f"{_MAX_TEXT_LENGTH} characters"
_FILLER: Final[str] = "a"
_INVALID_CONTENT_PARAMETERS: Final[tuple[str, str]] = ("make_value", "expected_type")
_INVALID_CONTENT_CASES: Final[tuple[tuple[Callable[[], ValueObject], type[ValueObject]], ...]] = (
    (lambda: TextSpan(text=""), TextSpan),
    (lambda: ParagraphBlock(spans=()), ParagraphBlock),
    (lambda: HeadingBlock(text=" "), HeadingBlock),
    (lambda: HeadingBlock(text=_HEADING, level=1), HeadingBlock),
    (lambda: QuoteBlock(spans=()), QuoteBlock),
    (lambda: ListBlock(items=()), ListBlock),
    (lambda: ListBlock(items=((),)), ListBlock),
    (lambda: CodeBlock(code=" "), CodeBlock),
    (lambda: Url(value="file:///post"), Url),
    (lambda: Url(value="https:/path"), Url),
    (lambda: Url(value=_POST_URL.ljust(_MAX_URL_LENGTH + 1, _FILLER)), Url),
    (lambda: PostTitle(value=" "), PostTitle),
    (lambda: PostTitle(value=_FILLER * (_MAX_TITLE_LENGTH + 1)), PostTitle),
    (lambda: Slug(value=_FILLER * (_MAX_SLUG_LENGTH + 1)), Slug),
    (lambda: Slug(value="two--words"), Slug),
    (lambda: Slug(value="ёлка"), Slug),
)

_ELLIPSIS: Final[str] = "…"
_EXCERPT_WORD: Final[str] = "word"
_EXCERPT_MAX_LENGTH: Final[int] = 280
_EXCERPT_PARAMETERS: Final[tuple[str, str]] = ("text", "expected")
_EXCERPT_CASES: Final[tuple[tuple[str, str], ...]] = (
    (f"{_EXCERPT_WORD} " * 80, " ".join((_EXCERPT_WORD,) * 55) + _ELLIPSIS),
    (
        _FILLER * (_EXCERPT_MAX_LENGTH + 1),
        _FILLER * (_EXCERPT_MAX_LENGTH - len(_ELLIPSIS)) + _ELLIPSIS,
    ),
)
_RAW_TITLE: Final[str] = "  Ёлка\tи Café!\n"
_NORMALIZED_TITLE: Final[str] = "Ёлка и Café!"
_RAW_SLUG: Final[str] = "  ELKA-I-CAFE  "
_NORMALIZED_SLUG: Final[str] = "elka-i-cafe"


# UNIT-12
def test_content_preserves_block_order_and_collects_unique_media() -> None:
    media: MediaId = MediaId(uuid4())
    span: TextSpan = TextSpan(text=_TEXT, bold=True)
    url: Url = Url(value=_PADDED_POST_URL)
    content: PostContent = PostContent(
        blocks=(
            HeadingBlock(text=_PADDED_HEADING, level=_HEADING_LEVEL),
            ParagraphBlock(spans=(span, TextSpan(text=_ITALIC_FRAGMENT, italic=True))),
            QuoteBlock(spans=(span,)),
            ListBlock(items=((span,), (TextSpan(text=_SECOND_ITEM),))),
            CodeBlock(code=_CODE, language=_CODE_LANGUAGE),
            ImageBlock(media_id=media, caption=_IMAGE_CAPTION),
            ImageBlock(media_id=media),
            LinkBlock(url=url),
            LinkBlock(url=Url(value=_AUTHOR_URL), title=_AUTHOR_LINK_TITLE),
        ),
    )

    assert url.value == _POST_URL
    assert content.media_ids == frozenset({media})
    assert content.plain_text == _EXPECTED_PLAIN_TEXT
    assert content.excerpt == _EXPECTED_EXCERPT


# UNIT-13
def test_image_blocks_reference_media_by_id(fixed_time: datetime) -> None:
    asset: MediaAsset = MediaAsset(
        id=MediaId(uuid4()),
        storage_key=_IMAGE_KEY,
        format=ImageFormat.JPEG,
        size_bytes=_IMAGE_SIZE_BYTES,
        width=_IMAGE_WIDTH,
        height=_IMAGE_HEIGHT,
        checksum=_IMAGE_CHECKSUM,
        uploaded_by=UserId(uuid4()),
        created_at=fixed_time,
    )
    content: PostContent = PostContent(blocks=(ImageBlock(media_id=asset.id),))

    assert content.media_ids == frozenset({asset.id})
    assert asset.format.mime_type == _JPEG_MIME_TYPE
    assert asset.format.extension == _JPEG_EXTENSION
    assert _IMAGE_CHECKSUM.decode() not in repr(asset)


# UNIT-14
@pytest.mark.parametrize(
    _INVALID_CONTENT_PARAMETERS,
    _INVALID_CONTENT_CASES,
    ids=(
        "empty-span",
        "empty-paragraph",
        "blank-heading",
        "invalid-heading-level",
        "empty-quote",
        "empty-list",
        "empty-list-item",
        "blank-code",
        "unsupported-url-scheme",
        "missing-url-host",
        "url-too-long",
        "blank-title",
        "title-too-long",
        "slug-too-long",
        "doubled-hyphen",
        "non-ascii-slug",
    ),
)
def test_invalid_content_reports_its_type(
    make_value: Callable[[], ValueObject],
    expected_type: type[ValueObject],
) -> None:
    exc: pytest.ExceptionInfo[ValidationError]
    with pytest.raises(ValidationError) as exc:
        make_value()

    assert exc.value.subject == expected_type.__name__


# UNIT-15
def test_content_limits_are_inclusive() -> None:
    image: ImageBlock = ImageBlock(media_id=MediaId(uuid4()))
    assert len(PostContent(blocks=(image,) * _MAX_BLOCKS).blocks) == _MAX_BLOCKS
    with pytest.raises(ValidationError, match=_BLOCK_LIMIT_ERROR):
        PostContent(blocks=(image,) * _EXCESS_BLOCK_COUNT)

    longest_code: CodeBlock = CodeBlock(code=_FILLER * _MAX_TEXT_LENGTH)
    assert len(PostContent(blocks=(longest_code,)).plain_text) == _MAX_TEXT_LENGTH
    with pytest.raises(ValidationError, match=_TEXT_LIMIT_ERROR):
        PostContent(blocks=(CodeBlock(code=_FILLER * _EXCESS_TEXT_LENGTH),))


# UNIT-16
@pytest.mark.parametrize(
    _EXCERPT_PARAMETERS, _EXCERPT_CASES, ids=("word-boundary", "unbroken-text")
)
def test_excerpt_is_truncated_at_a_word_boundary_when_available(text: str, expected: str) -> None:
    content: PostContent = PostContent(blocks=(ParagraphBlock(spans=(TextSpan(text=text),)),))

    assert content.excerpt == expected


# UNIT-17
def test_title_and_slug_are_normalized() -> None:
    title: PostTitle = PostTitle(value=_RAW_TITLE)
    slug: Slug = Slug(value=_RAW_SLUG)

    assert str(title) == _NORMALIZED_TITLE
    assert str(slug) == _NORMALIZED_SLUG
