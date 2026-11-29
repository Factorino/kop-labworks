from enum import StrEnum, auto


class DesiredPresence(StrEnum):
    PRESENT = auto()
    ABSENT = auto()


class SyncState(StrEnum):
    """Synchronization state of a post in a channel.

    Attributes:
        SYNCED: The external copy matches the desired state.
        PENDING: A task is in the outbox.
        QUEUED: The relay has handed the task to the broker.
        IN_FLIGHT: A worker is processing the delivery.
        FAILED: Another attempt is scheduled for `next_retry_at`.
        NEEDS_REVIEW: Automatic retries have stopped and the delivery needs manual review.
    """

    SYNCED = auto()
    PENDING = auto()
    QUEUED = auto()
    IN_FLIGHT = auto()
    FAILED = auto()
    NEEDS_REVIEW = auto()


class SyncAction(StrEnum):
    PUBLISH = auto()
    EDIT = auto()
    DELETE = auto()
