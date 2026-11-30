from uuid import UUID, uuid4

from dishka import AsyncContainer
import structlog

from kop.application.commands.delivery.sync_post_target import (
    SyncPostTarget,
    SyncPostTargetRequest,
)
from kop.application.interfaces.messaging.task_broker import IncomingTask
from kop.application.services.delivery import TARGET_ID_KEY
from kop.domain.identifiers import PostTargetId


_logger: structlog.stdlib.BoundLogger = structlog.stdlib.get_logger(__name__)


class SyncTaskHandler:
    """Turns a sync task from the broker into a run of SyncPostTarget.

    Each task gets a request scope of its own — its own database session and
    transactions — exactly as an HTTP request does in the API.
    """

    def __init__(self, container: AsyncContainer) -> None:
        self._container: AsyncContainer = container

    async def __call__(self, task: IncomingTask) -> None:
        target_id: PostTargetId | None = _target_id(task)
        if target_id is None:
            _logger.error("task.without_target", message_id=task.message_id)
            return

        with structlog.contextvars.bound_contextvars(
            trace_id=task.trace_id or uuid4().hex,
            task_id=task.message_id,
            target_id=str(target_id),
        ):
            async with self._container() as scope:
                interactor: SyncPostTarget = await scope.get(SyncPostTarget)
                await interactor.execute(SyncPostTargetRequest(target_id=target_id))


def _target_id(task: IncomingTask) -> PostTargetId | None:
    raw: object = task.payload.get(TARGET_ID_KEY)
    try:
        return PostTargetId(UUID(str(raw)))
    except ValueError:
        return None
