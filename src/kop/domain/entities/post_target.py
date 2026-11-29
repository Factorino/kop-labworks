from collections.abc import Mapping
from datetime import datetime
from types import MappingProxyType
from typing import Any, Final, NewType

from kop.domain.entities.base import Entity, entity
from kop.domain.enums.delivery import DesiredPresence, SyncAction, SyncState
from kop.domain.errors.delivery import DeliveryStateError
from kop.domain.identifiers import ChannelId, PostId, PostTargetId


__all__: list[str] = ["ExternalPostRef", "PostTarget", "PostTargetId"]

ExternalPostRef = NewType("ExternalPostRef", str)


@entity
class PostTarget(Entity[PostTargetId]):
    """One post in one channel, reconciled towards a desired state.

    Admin actions update the desired state. A worker decides whether to publish,
    edit or delete by comparing that state with the current external copy.
    """

    post_id: PostId
    channel_id: ChannelId

    # A deselected channel keeps its row until the copy out there is removed.
    selected: bool = True
    desired: DesiredPresence = DesiredPresence.ABSENT
    desired_revision: int = 0

    sync_state: SyncState = SyncState.SYNCED

    external_id: ExternalPostRef | None = None
    external_url: str | None = None
    # Adapter-specific data needed to edit or delete later.
    external_meta: dict[str, Any]
    published_revision: int | None = None
    published_at: datetime | None = None

    attempts: int = 0
    next_retry_at: datetime | None = None
    in_flight_since: datetime | None = None
    last_error: str | None = None

    updated_at: datetime

    @property
    def is_published(self) -> bool:
        return self.external_id is not None

    @property
    def can_start(self) -> bool:
        return self.sync_state in _ALLOWED_STATES["start"]

    @property
    def next_action(self) -> SyncAction | None:
        match self.desired, self.is_published, self.published_revision:
            case DesiredPresence.ABSENT, True, _:
                return SyncAction.DELETE
            case DesiredPresence.PRESENT, False, _:
                return SyncAction.PUBLISH
            case DesiredPresence.PRESENT, True, revision if (
                revision is None or revision < self.desired_revision
            ):
                return SyncAction.EDIT
            case _:
                return None

    def follow(self, *, public: bool, revision: int, now: datetime) -> bool:
        if public and self.selected:
            return self.want_present(revision, now)
        return self.want_absent(now)

    def select(self, now: datetime) -> None:
        self.selected = True
        self.updated_at = now

    def deselect(self, now: datetime) -> None:
        self.selected = False
        self.updated_at = now

    def want_present(self, revision: int, now: datetime) -> bool:
        self.desired = DesiredPresence.PRESENT
        self.desired_revision = max(self.desired_revision, revision)
        return self._mark_dirty(now)

    def want_absent(self, now: datetime) -> bool:
        self.desired = DesiredPresence.ABSENT
        return self._mark_dirty(now)

    def mark_queued(self, now: datetime) -> None:
        if self.sync_state in _ALLOWED_STATES["mark_queued"]:
            self.sync_state = SyncState.QUEUED
            self.updated_at = now

    def start(self, now: datetime) -> None:
        self._validate_state("start")
        self.sync_state = SyncState.IN_FLIGHT
        self.attempts += 1
        self.in_flight_since = now
        self.next_retry_at = None
        self.updated_at = now

    def settle(self, now: datetime) -> bool:
        self.sync_state = SyncState.SYNCED
        self._clear_progress(now)
        return False

    def complete(
        self,
        action: SyncAction,
        now: datetime,
        *,
        revision: int,
        external_id: ExternalPostRef | None = None,
        external_url: str | None = None,
        external_meta: dict[str, Any] | None = None,
    ) -> bool:
        self._validate_state("complete")

        match action:
            case SyncAction.PUBLISH:
                self.external_id = external_id
                self.external_url = external_url
                self.published_at = now
                self._record_published_revision(revision, external_meta)
            case SyncAction.EDIT:
                self._record_published_revision(revision, external_meta)
            case SyncAction.DELETE:
                self.external_id = None
                self.external_url = None
                self.external_meta = {}
                self.published_revision = None

        self.sync_state = SyncState.SYNCED
        self._clear_progress(now)
        # A change made during the call found a task outstanding and sent none.
        return self._mark_dirty(now)

    def fail(
        self,
        error: str,
        now: datetime,
        *,
        retry_at: datetime | None,
        count_attempt: bool = True,
    ) -> None:
        """Record a failed attempt, retried at `retry_at` or handed to a person.

        `count_attempt=False` gives the attempt back, for rate limiting.
        """
        self._validate_state("fail")
        if not count_attempt:
            self.attempts = max(0, self.attempts - 1)
        self.last_error = error
        self.in_flight_since = None
        self.next_retry_at = retry_at
        self.sync_state = SyncState.NEEDS_REVIEW if retry_at is None else SyncState.FAILED
        self.updated_at = now

    def abandon(self, reason: str, now: datetime) -> None:
        self._validate_state("abandon")
        self.sync_state = SyncState.NEEDS_REVIEW
        self.last_error = reason
        self.in_flight_since = None
        self.updated_at = now

    def retry(self, now: datetime) -> bool:
        self._validate_state("retry")
        self.sync_state = SyncState.PENDING
        self._clear_progress(now)
        return True

    def _record_published_revision(
        self,
        revision: int,
        external_meta: dict[str, Any] | None,
    ) -> None:
        if external_meta is not None:
            self.external_meta = external_meta
        self.published_revision = revision

    def _mark_dirty(self, now: datetime) -> bool:
        self.updated_at = now
        if self.next_action is None or self.sync_state in _TASK_OUTSTANDING:
            return False
        self.sync_state = SyncState.PENDING
        self._clear_progress(now)
        return True

    def _clear_progress(self, now: datetime) -> None:
        self.attempts = 0
        self.next_retry_at = None
        self.in_flight_since = None
        self.last_error = None
        self.updated_at = now

    def _validate_state(self, action: str) -> None:
        if self.sync_state not in _ALLOWED_STATES[action]:
            raise DeliveryStateError(action=action, state=self.sync_state)


_ALLOWED_STATES: Final[Mapping[str, frozenset[SyncState]]] = MappingProxyType(
    {
        "mark_queued": frozenset({SyncState.PENDING, SyncState.FAILED}),
        # A worker may receive a new or retry task before the relay records QUEUED.
        "start": frozenset({SyncState.PENDING, SyncState.QUEUED, SyncState.FAILED}),
        # A timed-out call can still return after the reaper has marked it for review.
        "complete": frozenset({SyncState.IN_FLIGHT, SyncState.NEEDS_REVIEW}),
        "fail": frozenset({SyncState.IN_FLIGHT}),
        "abandon": frozenset({SyncState.IN_FLIGHT}),
        "retry": frozenset({SyncState.FAILED, SyncState.NEEDS_REVIEW}),
    },
)

_TASK_OUTSTANDING: Final[frozenset[SyncState]] = frozenset(
    {SyncState.PENDING, SyncState.QUEUED, SyncState.IN_FLIGHT},
)
