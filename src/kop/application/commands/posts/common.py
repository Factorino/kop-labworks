"""Checks shared by the use cases that write a post's content or slug."""

from typing import TYPE_CHECKING, Final

from kop.application.errors.media import UnknownMediaReferenceError
from kop.application.errors.post import SlugAlreadyExistsError
from kop.application.interfaces.common.slug_generator import ISlugGenerator
from kop.application.interfaces.repositories.media import IMediaRepository
from kop.application.interfaces.repositories.post import IPostRepository
from kop.domain.identifiers import PostId
from kop.domain.value_objects.content import PostContent
from kop.domain.value_objects.post_title import PostTitle
from kop.domain.value_objects.slug import Slug


if TYPE_CHECKING:
    from kop.domain.identifiers import MediaId


async def ensure_media_exist(media_repository: IMediaRepository, content: PostContent) -> None:
    media_ids: frozenset[MediaId] = content.media_ids
    if not media_ids:
        return

    missing: frozenset[MediaId] = await media_repository.find_missing(media_ids)
    if missing:
        missing_ids: tuple[str, ...] = tuple(sorted(str(media_id) for media_id in missing))
        raise UnknownMediaReferenceError(media_ids=missing_ids)


async def claim_slug(
    post_repository: IPostRepository,
    slug: Slug,
    *,
    exclude: PostId | None = None,
) -> Slug:
    if await post_repository.exists_by_slug(slug, exclude=exclude):
        raise SlugAlreadyExistsError(slug=str(slug))
    return slug


async def generate_available_slug(
    post_repository: IPostRepository,
    generator: ISlugGenerator,
    title: PostTitle,
) -> Slug:
    slug: Slug = generator.generate(title)
    if not await post_repository.exists_by_slug(slug):
        return slug

    for number in range(2, _MAX_SLUG_SUFFIX_ATTEMPTS + 2):
        candidate: Slug = generator.generate(title, suffix=number)
        if not await post_repository.exists_by_slug(candidate):
            return candidate

    raise SlugAlreadyExistsError(slug=str(slug))


_MAX_SLUG_SUFFIX_ATTEMPTS: Final[int] = 50
