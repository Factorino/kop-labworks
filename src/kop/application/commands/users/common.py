from kop.application.errors.auth import AccessDeniedError
from kop.application.errors.user import UserNotFoundError
from kop.application.interfaces.repositories.user import IUserRepository
from kop.application.services.access import AccessService
from kop.domain.entities.user import User
from kop.domain.enums.permission import Permission
from kop.domain.identifiers import UserId


async def lock_staff_target(
    user_repo: IUserRepository,
    access: AccessService,
    *,
    actor_id: UserId,
    target_id: UserId,
) -> User:
    """Lock staff accounts in ID order and check the actor's current authority."""
    accounts: dict[UserId, User | None] = {
        user_id: await user_repo.find_by_id(user_id, for_update=True)
        for user_id in sorted((actor_id, target_id))
    }

    actor: User | None = accounts[actor_id]
    if actor is None:
        raise AccessDeniedError
    access.require(actor, Permission.MANAGE_STAFF)

    target: User | None = accounts[target_id]
    if target is None:
        raise UserNotFoundError(value=target_id)
    return target
