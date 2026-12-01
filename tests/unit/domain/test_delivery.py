# --- UNIT: Delivery state and channel domain rules --------------------------

from collections.abc import Mapping
from datetime import datetime, timedelta
from types import MappingProxyType
from typing import Final
from uuid import uuid4

import pytest

from kop.domain.entities.channel import Channel, ChannelDestination, ChannelId
from kop.domain.entities.post import PostId
from kop.domain.entities.post_target import ExternalPostRef, PostTarget, PostTargetId
from kop.domain.enums.delivery import DesiredPresence, SyncAction, SyncState
from kop.domain.errors.common import ValidationError
from kop.domain.errors.delivery import DeliveryStateError
from kop.domain.value_objects.channel_type import ChannelType


_INITIAL_REVISION: Final[int] = 1
_UPDATED_REVISION: Final[int] = 2
_NO_ATTEMPTS: Final[int] = 0
_FIRST_ATTEMPT: Final[int] = 1
_SECOND_ATTEMPT: Final[int] = 2
_TIME_STEP: Final[timedelta] = timedelta(minutes=1)

_EXTERNAL_ID: Final[ExternalPostRef] = ExternalPostRef("external-1")
_EXTERNAL_URL: Final[str] = "https://example.org/post"
_EXTERNAL_META: Final[Mapping[str, str]] = MappingProxyType({"format": "text"})
_TEMPORARY_ERROR: Final[str] = "Temporary error"
_RATE_LIMIT_ERROR: Final[str] = "Rate limited"
_PERMANENT_ERROR: Final[str] = "Permanent error"
_TIMEOUT_REASON: Final[str] = "Timed out"
_NETWORK_ERROR: Final[str] = "Network error"

_START_ERROR: Final[str] = "start"
_COMPLETE_ERROR: Final[str] = "complete"
_FAIL_ERROR: Final[str] = "fail"
_ABANDON_ERROR: Final[str] = "abandon"
_RETRY_ERROR: Final[str] = "retry"

_RAW_CHANNEL_TYPE: Final[str] = " Custom_Channel "
_NORMALIZED_CHANNEL_TYPE: Final[str] = "custom_channel"
_INVALID_CHANNEL_TYPE: Final[str] = "1channel"
_CHANNEL_TYPE_ERROR: Final[str] = "Invalid ChannelType"
_CHANNEL_TITLE: Final[str] = "Original"
_RENAMED_CHANNEL_TITLE: Final[str] = "Renamed"
_CHANNEL_DESTINATION: Final[ChannelDestination] = ChannelDestination("destination")


@pytest.fixture
def target(fixed_time: datetime) -> PostTarget:
    return PostTarget(
        id=PostTargetId(uuid4()),
        post_id=PostId(uuid4()),
        channel_id=ChannelId(uuid4()),
        external_meta={},
        updated_at=fixed_time,
    )


# UNIT-18
def test_delivery_reconciles_a_change_made_during_publication(target: PostTarget) -> None:
    now: datetime = target.updated_at

    assert target.follow(public=True, revision=_INITIAL_REVISION, now=now)
    assert (target.sync_state, target.next_action) == (SyncState.PENDING, SyncAction.PUBLISH)

    target.mark_queued(now)
    assert (target.sync_state, target.can_start) == (SyncState.QUEUED, True)

    target.start(now)

    assert not target.follow(public=True, revision=_UPDATED_REVISION, now=now)
    assert not target.follow(public=True, revision=_INITIAL_REVISION, now=now)
    assert target.desired_revision == _UPDATED_REVISION

    assert target.complete(
        SyncAction.PUBLISH,
        now,
        revision=_INITIAL_REVISION,
        external_id=_EXTERNAL_ID,
        external_url=_EXTERNAL_URL,
        external_meta=dict(_EXTERNAL_META),
    )
    assert (target.sync_state, target.next_action) == (SyncState.PENDING, SyncAction.EDIT)
    assert (target.external_id, target.external_url, target.published_at) == (
        _EXTERNAL_ID,
        _EXTERNAL_URL,
        now,
    )
    assert target.external_meta == _EXTERNAL_META

    target.start(now)
    assert not target.complete(SyncAction.EDIT, now, revision=_UPDATED_REVISION)
    assert (target.sync_state, target.next_action) == (SyncState.SYNCED, None)
    assert (target.external_meta, target.published_revision) == (_EXTERNAL_META, _UPDATED_REVISION)

    assert target.follow(public=False, revision=_UPDATED_REVISION, now=now)
    assert target.next_action is SyncAction.DELETE

    target.start(now)
    assert not target.complete(SyncAction.DELETE, now, revision=_UPDATED_REVISION)
    assert (target.desired, target.sync_state) == (DesiredPresence.ABSENT, SyncState.SYNCED)
    assert not target.is_published
    assert (target.external_url, target.external_meta, target.published_revision) == (
        None,
        {},
        None,
    )
    assert target.published_at == now


# UNIT-19
def test_external_copy_with_unknown_revision_is_edited(target: PostTarget) -> None:
    target.external_id = _EXTERNAL_ID

    assert target.want_present(_INITIAL_REVISION, target.updated_at)
    assert target.next_action is SyncAction.EDIT


# UNIT-20
def test_deselection_before_publication_leaves_no_work(target: PostTarget) -> None:
    now: datetime = target.updated_at

    assert target.want_present(_INITIAL_REVISION, now)
    target.deselect(now)
    assert not target.follow(public=True, revision=_INITIAL_REVISION, now=now)
    assert (target.desired, target.next_action) == (DesiredPresence.ABSENT, None)

    assert not target.settle(now)

    target.mark_queued(now)
    assert (target.sync_state, target.attempts, target.can_start) == (
        SyncState.SYNCED,
        _NO_ATTEMPTS,
        False,
    )

    target.select(now)
    assert target.follow(public=True, revision=_INITIAL_REVISION, now=now)
    assert target.next_action is SyncAction.PUBLISH


# UNIT-21
def test_retry_schedule_and_attempt_count(target: PostTarget) -> None:
    now: datetime = target.updated_at
    retry_at: datetime = now + _TIME_STEP
    target.want_present(_INITIAL_REVISION, now)
    target.start(now)
    assert (target.in_flight_since, target.attempts) == (now, _FIRST_ATTEMPT)

    target.fail(_TEMPORARY_ERROR, now, retry_at=retry_at)
    assert (target.sync_state, target.next_retry_at, target.attempts) == (
        SyncState.FAILED,
        retry_at,
        _FIRST_ATTEMPT,
    )
    assert (target.in_flight_since, target.last_error) == (None, _TEMPORARY_ERROR)

    target.start(retry_at)
    assert (target.sync_state, target.next_retry_at, target.attempts) == (
        SyncState.IN_FLIGHT,
        None,
        _SECOND_ATTEMPT,
    )

    target.fail(_RATE_LIMIT_ERROR, retry_at, retry_at=retry_at, count_attempt=False)
    assert target.attempts == _FIRST_ATTEMPT

    assert target.retry(retry_at)
    assert (target.sync_state, target.next_retry_at, target.attempts) == (
        SyncState.PENDING,
        None,
        _NO_ATTEMPTS,
    )
    assert target.last_error is None

    target.start(retry_at)
    target.fail(_PERMANENT_ERROR, retry_at, retry_at=None)
    assert (target.sync_state, target.next_retry_at) == (SyncState.NEEDS_REVIEW, None)
    assert target.retry(retry_at)


# UNIT-22
def test_relay_can_mark_a_failed_delivery_as_queued(target: PostTarget) -> None:
    now: datetime = target.updated_at
    retry_at: datetime = now + _TIME_STEP
    target.want_present(_INITIAL_REVISION, now)
    target.start(now)
    target.fail(_TEMPORARY_ERROR, now, retry_at=retry_at)

    target.mark_queued(retry_at)

    assert (target.sync_state, target.next_retry_at) == (SyncState.QUEUED, retry_at)
    assert target.attempts == _FIRST_ATTEMPT


# UNIT-23
def test_late_completion_after_abandonment_is_accepted(target: PostTarget) -> None:
    now: datetime = target.updated_at
    later: datetime = now + _TIME_STEP
    target.want_present(_INITIAL_REVISION, now)
    target.start(now)
    target.abandon(_TIMEOUT_REASON, later)

    assert (target.sync_state, target.in_flight_since, target.last_error) == (
        SyncState.NEEDS_REVIEW,
        None,
        _TIMEOUT_REASON,
    )
    assert not target.complete(
        SyncAction.PUBLISH,
        later,
        revision=_INITIAL_REVISION,
        external_id=_EXTERNAL_ID,
    )
    assert (target.sync_state, target.last_error, target.attempts) == (
        SyncState.SYNCED,
        None,
        _NO_ATTEMPTS,
    )
    assert target.is_published


# UNIT-24
def test_delivery_rejects_invalid_transitions(target: PostTarget) -> None:
    now: datetime = target.updated_at
    with pytest.raises(DeliveryStateError, match=_START_ERROR):
        target.start(now)
    with pytest.raises(DeliveryStateError, match=_COMPLETE_ERROR):
        target.complete(SyncAction.PUBLISH, now, revision=_INITIAL_REVISION)
    with pytest.raises(DeliveryStateError, match=_FAIL_ERROR):
        target.fail(_NETWORK_ERROR, now, retry_at=None)
    with pytest.raises(DeliveryStateError, match=_ABANDON_ERROR):
        target.abandon(_TIMEOUT_REASON, now)
    with pytest.raises(DeliveryStateError, match=_RETRY_ERROR):
        target.retry(now)

    assert target.sync_state is SyncState.SYNCED


# UNIT-25
def test_a_channel_accepts_an_adapter_type_and_tracks_changes(fixed_time: datetime) -> None:
    later: datetime = fixed_time + _TIME_STEP
    channel: Channel = Channel(
        id=ChannelId(uuid4()),
        type=ChannelType(value=_RAW_CHANNEL_TYPE),
        title=_CHANNEL_TITLE,
        destination=_CHANNEL_DESTINATION,
        created_at=fixed_time,
        updated_at=fixed_time,
    )

    assert str(channel.type) == _NORMALIZED_CHANNEL_TYPE

    with pytest.raises(ValidationError, match=_CHANNEL_TYPE_ERROR):
        ChannelType(value=_INVALID_CHANNEL_TYPE)

    channel.rename(_RENAMED_CHANNEL_TITLE, later)
    assert (channel.title, channel.updated_at) == (_RENAMED_CHANNEL_TITLE, later)

    channel.deactivate(later)
    assert (channel.is_active, channel.updated_at) == (False, later)

    channel.activate(later)
    assert (channel.is_active, channel.updated_at) == (True, later)
