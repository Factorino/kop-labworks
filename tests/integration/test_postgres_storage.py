# --- PG: Repository mapping, database constraints, and back-office readers --

from __future__ import annotations

from dataclasses import asdict, replace
from typing import TYPE_CHECKING
from uuid import uuid4

import pytest
from tests.integration.data import NOW, make_channel, make_post, make_user

from kop.application.dto.query.filter import Filter
from kop.application.dto.query.pagination import Page, Pagination
from kop.application.dto.query.sort import Sort
from kop.application.errors.channel import ChannelAlreadyExistsError, ChannelNotFoundError
from kop.application.errors.post import SlugAlreadyExistsError
from kop.application.errors.user import UsernameAlreadyExistsError
from kop.application.interfaces.readers.post import PostFilterField, PostSortField
from kop.application.interfaces.readers.user import UserFilterField, UserSortField
from kop.domain.entities.media_asset import MediaAsset, StorageKey
from kop.domain.entities.post_target import ExternalPostRef, PostTarget
from kop.domain.enums.delivery import DesiredPresence, SyncState
from kop.domain.enums.image_format import ImageFormat
from kop.domain.enums.post_status import PostStatus
from kop.domain.enums.user_role import UserRole
from kop.domain.errors.common import ValidationError
from kop.domain.identifiers import ChannelId, MediaId, PostId, PostTargetId, UserId
from kop.domain.value_objects.content import ImageBlock, PostContent
from kop.infrastructure.database.readers.post import SAPostReader
from kop.infrastructure.database.readers.user import SAUserReader
from kop.infrastructure.database.repositories.channel import SAChannelRepository
from kop.infrastructure.database.repositories.media import SAMediaRepository
from kop.infrastructure.database.repositories.post import SAPostRepository
from kop.infrastructure.database.repositories.post_target import SAPostTargetRepository
from kop.infrastructure.database.repositories.user import SAUserRepository
from kop.infrastructure.database.transaction_manager import SATransactionManager


if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

    from kop.application.dto.views.post import PostSummaryView
    from kop.application.dto.views.user import UserView
    from kop.domain.entities.channel import Channel
    from kop.domain.entities.post import Post
    from kop.domain.entities.user import User


# PG-03
async def test_repositories_round_trip_domain_state(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    user: User = make_user(role=UserRole.MODERATOR)
    asset: MediaAsset = MediaAsset(
        id=MediaId(uuid4()),
        storage_key=StorageKey("photo.png"),
        format=ImageFormat.PNG,
        size_bytes=40,
        width=3,
        height=2,
        checksum=b"x" * 32,
        original_filename="photo.png",
        uploaded_by=user.id,
        created_at=NOW,
    )

    post: Post = make_post(user.id)
    post.edit(
        editor=user.id,
        now=NOW,
        content=PostContent(
            blocks=(
                *post.content.blocks,
                ImageBlock(media_id=asset.id, caption="A photo"),
            )
        ),
    )
    post.publish(editor=user.id, now=NOW)

    channel: Channel = make_channel()
    target: PostTarget = PostTarget(
        id=PostTargetId(uuid4()),
        post_id=post.id,
        channel_id=channel.id,
        external_id=ExternalPostRef("42"),
        external_meta={"message_ids": [42], "has_photo": True},
        desired=DesiredPresence.PRESENT,
        published_revision=post.revision,
        desired_revision=post.revision,
        sync_state=SyncState.SYNCED,
        updated_at=NOW,
    )

    async with sessions() as session:
        await SAUserRepository(session).add(user)
        await session.flush()
        await SAMediaRepository(session).add(asset)
        await SAPostRepository(session).add(post)
        await SAChannelRepository(session).add(channel)
        await session.flush()
        await SAPostTargetRepository(session).add(target)
        await session.commit()

    async with sessions() as session:
        stored_user: User | None = await SAUserRepository(session).find_by_username(user.username)
        stored_post: Post | None = await SAPostRepository(session).find_by_id(post.id)
        stored_channel: Channel | None = await SAChannelRepository(session).find_by_id(channel.id)
        stored_target: PostTarget | None = await SAPostTargetRepository(session).find_by_id(
            target.id
        )

        assert stored_user is not None
        assert stored_post is not None
        assert stored_channel is not None
        assert stored_target is not None

        assert asdict(stored_user) == asdict(user)
        assert asdict(stored_post) == asdict(post)
        assert asdict(stored_channel) == asdict(channel)
        assert asdict(stored_target) == asdict(target)

        media: dict[MediaId, MediaAsset] = await SAMediaRepository(session).find_many(
            frozenset({asset.id})
        )
        assert asdict(media[asset.id]) == asdict(asset)


# PG-04
async def test_unique_constraints_translate_and_roll_back_real_postgres_errors(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    user: User = make_user()
    post: Post = make_post(user.id)
    channel: Channel = make_channel()

    async with sessions() as session:
        tx: SATransactionManager = SATransactionManager(session)
        users: SAUserRepository = SAUserRepository(session)
        posts: SAPostRepository = SAPostRepository(session)
        channels: SAChannelRepository = SAChannelRepository(session)

        await users.add(user)
        await tx.flush()
        await posts.add(post)
        await channels.add(channel)
        await tx.commit()

        await users.add(replace(user, id=UserId(uuid4())))
        with pytest.raises(UsernameAlreadyExistsError):
            await tx.commit()

        await posts.add(replace(post, id=PostId(uuid4())))
        with pytest.raises(SlugAlreadyExistsError):
            await tx.commit()

        await channels.add(replace(channel, id=ChannelId(uuid4())))
        with pytest.raises(ChannelAlreadyExistsError):
            await tx.commit()

        recovered: User = make_user("recovered")
        await users.add(recovered)
        await tx.commit()

    async with sessions() as session:
        assert await SAUserRepository(session).exists_by_username(recovered.username)


# PG-06
async def test_user_reader_filters_roles_sorts_and_counts_pages(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        for name, role in [
            ("editor-a", UserRole.MODERATOR),
            ("editor-b", UserRole.MODERATOR),
            ("operator", UserRole.ADMIN),
            ("excluded", UserRole.ADMIN),
        ]:
            await SAUserRepository(session).add(make_user(name, role))
        await session.commit()

        reader: SAUserReader = SAUserReader(session)
        filters: Filter[UserFilterField] = Filter[UserFilterField].model_validate(
            {
                "params": [
                    {"field": "role", "operator": "in", "value": ["moderator", "admin"]},
                    {
                        "field": "username",
                        "operator": "in",
                        "value": ["editor-a", "editor-b", "operator"],
                    },
                ]
            }
        )
        sort: Sort[UserSortField] = Sort[UserSortField].model_validate(
            {
                "params": [
                    {"field": "role", "direction": "asc"},
                    {"field": "username", "direction": "asc"},
                ]
            }
        )

        for number, expected in enumerate(["editor-a", "editor-b", "operator"], start=1):
            page: Page[UserView] = await reader.search(
                filters, sort, Pagination(page=number, page_size=1)
            )
            assert page.meta.total == 3
            assert [user.username for user in page.data] == [expected]

        invalid: Filter[UserFilterField] = Filter[UserFilterField].model_validate(
            {
                "params": [
                    {"field": "role", "operator": "eq", "value": "owner"},
                ]
            }
        )
        with pytest.raises(ValidationError, match="unknown staff role"):
            await reader.search(invalid)


# PG-06
async def test_post_reader_filters_status_and_title_then_counts_sorted_pages(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    async with sessions() as session:
        user: User = make_user()
        await SAUserRepository(session).add(user)
        await session.flush()
        for slug in ["blog-a", "blog-b", "blog-c", "other"]:
            post: Post = make_post(user.id, slug)
            if slug == "blog-c":
                post.publish(editor=user.id, now=NOW)
            await SAPostRepository(session).add(post)
        await session.commit()

        reader: SAPostReader = SAPostReader(session)
        filters: Filter[PostFilterField] = Filter[PostFilterField].model_validate(
            {
                "params": [
                    {"field": "status", "operator": "eq", "value": PostStatus.DRAFT.value},
                    {"field": "title", "operator": "ilike", "value": "BLOG-%"},
                ]
            }
        )
        sort: Sort[PostSortField] = Sort[PostSortField].model_validate(
            {
                "params": [
                    {"field": "title", "direction": "desc"},
                ]
            }
        )

        for number, expected in enumerate(["blog-b", "blog-a"], start=1):
            page: Page[PostSummaryView] = await reader.search(
                filters, sort, Pagination(page=number, page_size=1)
            )
            assert page.meta.total == 2
            assert [post.slug for post in page.data] == [expected]

        invalid: Filter[PostFilterField] = Filter[PostFilterField].model_validate(
            {
                "params": [
                    {"field": "author_id", "operator": "eq", "value": "invalid-uuid"},
                ]
            }
        )
        with pytest.raises(ValidationError):
            await reader.search(invalid)


# PG-10
async def test_channel_update_reports_a_concurrently_deleted_channel(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    channel: Channel = make_channel()
    async with sessions() as session:
        channels: SAChannelRepository = SAChannelRepository(session)
        await channels.add(channel)
        await session.commit()

        loaded: Channel | None = await channels.find_by_id(channel.id)
        assert loaded is not None
        loaded.rename("Changed title", NOW)

        async with sessions() as other:
            await SAChannelRepository(other).delete(channel)
            await other.commit()

        with pytest.raises(ChannelNotFoundError) as error:
            await channels.update(loaded)

        assert error.value.value == channel.id
        assert await channels.find_by_id(channel.id) is None
