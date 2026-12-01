# --- UNIT: Account deletion and session revocation --------------------------

from dataclasses import replace
from typing import Final
from unittest.mock import Mock, NonCallableMagicMock, call, create_autospec
from uuid import UUID

import pytest

from kop.application.commands.users.delete_user import DeleteUser, DeleteUserRequest
from kop.application.errors.auth import AccessDeniedError, AccountDisabledError
from kop.application.errors.common import ConflictError
from kop.application.errors.user import UserNotFoundError
from kop.application.interfaces.auth.session_provider import ISessionProvider
from kop.application.interfaces.common.transaction_manager import AbstractTransactionManager
from kop.application.interfaces.repositories.user import IUserRepository
from kop.application.services.access import AccessService
from kop.domain.entities.user import User
from kop.domain.enums.user_role import UserRole
from kop.domain.enums.user_status import UserStatus
from kop.domain.identifiers import UserId
from kop.domain.value_objects.username import Username


_TARGET_ID: Final[UserId] = UserId(UUID(int=1))
_REQUEST: Final[DeleteUserRequest] = DeleteUserRequest(user_id=_TARGET_ID)

type _DeleteUserFixture = tuple[
    DeleteUser,
    NonCallableMagicMock,
    NonCallableMagicMock,
    NonCallableMagicMock,
]


@pytest.fixture
def target_user(administrator: User) -> User:
    return replace(
        administrator,
        id=_TARGET_ID,
        username=Username(value="editor"),
        role=UserRole.MODERATOR,
    )


@pytest.fixture
def deletion(
    access: AccessService,
    identity: NonCallableMagicMock,
    administrator: User,
    target_user: User,
) -> _DeleteUserFixture:
    users: NonCallableMagicMock = create_autospec(IUserRepository, instance=True)
    users.find_by_id.side_effect = [target_user, administrator]
    sessions: NonCallableMagicMock = create_autospec(ISessionProvider, instance=True)
    tx: NonCallableMagicMock = create_autospec(AbstractTransactionManager, instance=True)
    tx.transaction.side_effect = lambda: AbstractTransactionManager.transaction(tx)

    return (
        DeleteUser(
            access=access,
            identity_provider=identity,
            user_repository=users,
            session_provider=sessions,
            transaction_manager=tx,
        ),
        users,
        sessions,
        tx,
    )


# UNIT-70
async def test_delete_user_revokes_sessions_only_after_removal_can_be_flushed(
    deletion: _DeleteUserFixture,
    administrator: User,
    target_user: User,
) -> None:
    delete: DeleteUser
    users: NonCallableMagicMock
    sessions: NonCallableMagicMock
    tx: NonCallableMagicMock
    delete, users, sessions, tx = deletion
    operations: Mock = Mock()
    operations.attach_mock(users.delete, "delete")
    operations.attach_mock(tx.flush, "flush")
    operations.attach_mock(sessions.revoke_all, "revoke_all")
    operations.attach_mock(tx.commit, "commit")

    await delete.execute(_REQUEST)

    assert users.find_by_id.await_args_list == [
        call(_TARGET_ID, for_update=True),
        call(administrator.id, for_update=True),
    ]
    assert operations.mock_calls == [
        call.delete(target_user),
        call.flush(),
        call.revoke_all(_TARGET_ID),
        call.commit(),
    ]
    assert users.delete.await_args.args[0] is target_user
    tx.rollback.assert_not_awaited()


# UNIT-71
async def test_delete_user_rejects_deletion_of_another_account_without_permission(
    deletion: _DeleteUserFixture,
    identity: NonCallableMagicMock,
    administrator: User,
) -> None:
    delete: DeleteUser
    users: NonCallableMagicMock
    sessions: NonCallableMagicMock
    tx: NonCallableMagicMock
    delete, users, sessions, tx = deletion

    identity.get_current_user.return_value = replace(administrator, role=UserRole.MODERATOR)
    with pytest.raises(AccessDeniedError):
        await delete.execute(_REQUEST)

    tx.transaction.assert_not_called()
    users.delete.assert_not_awaited()
    sessions.revoke_all.assert_not_awaited()


# UNIT-72
@pytest.mark.parametrize("role", [UserRole.MODERATOR, UserRole.ADMIN], ids=("moderator", "admin"))
async def test_staff_can_delete_their_own_account_and_revoke_every_session(
    deletion: _DeleteUserFixture,
    identity: NonCallableMagicMock,
    target_user: User,
    role: UserRole,
) -> None:
    delete: DeleteUser
    users: NonCallableMagicMock
    sessions: NonCallableMagicMock
    tx: NonCallableMagicMock
    delete, users, sessions, tx = deletion
    actor: User = replace(target_user, role=role)
    identity.get_current_user.return_value = actor
    users.find_by_id.side_effect = [actor]

    await delete.execute(_REQUEST)

    users.find_by_id.assert_awaited_once_with(actor.id, for_update=True)
    users.delete.assert_awaited_once_with(actor)
    sessions.revoke_all.assert_awaited_once_with(actor.id)
    tx.commit.assert_awaited_once()


# UNIT-73
@pytest.mark.parametrize(
    "status", [None, UserStatus.BLOCKED], ids=("deleted-account", "blocked-account")
)
async def test_self_deletion_checks_the_account_under_lock(
    deletion: _DeleteUserFixture,
    identity: NonCallableMagicMock,
    target_user: User,
    status: UserStatus | None,
) -> None:
    delete: DeleteUser
    users: NonCallableMagicMock
    sessions: NonCallableMagicMock
    tx: NonCallableMagicMock
    delete, users, sessions, tx = deletion
    identity.get_current_user.return_value = target_user
    if status is None:
        users.find_by_id.side_effect = [None]
        expected_error: type[Exception] = UserNotFoundError
    else:
        users.find_by_id.side_effect = [replace(target_user, status=status)]
        expected_error = AccountDisabledError

    with pytest.raises(expected_error):
        await delete.execute(_REQUEST)

    users.delete.assert_not_awaited()
    sessions.revoke_all.assert_not_awaited()
    tx.rollback.assert_awaited_once()


# UNIT-74
async def test_delete_user_reports_absent_account_without_revoking_sessions(
    deletion: _DeleteUserFixture,
    administrator: User,
) -> None:
    delete: DeleteUser
    users: NonCallableMagicMock
    sessions: NonCallableMagicMock
    tx: NonCallableMagicMock
    delete, users, sessions, tx = deletion
    users.find_by_id.side_effect = [None, administrator]

    with pytest.raises(UserNotFoundError):
        await delete.execute(_REQUEST)

    users.delete.assert_not_awaited()
    sessions.revoke_all.assert_not_awaited()
    tx.rollback.assert_awaited_once()


# UNIT-75
async def test_delete_user_checks_actor_against_locked_account(
    deletion: _DeleteUserFixture,
    administrator: User,
) -> None:
    delete: DeleteUser
    users: NonCallableMagicMock
    sessions: NonCallableMagicMock
    tx: NonCallableMagicMock
    delete, users, sessions, tx = deletion
    users.find_by_id.side_effect = [None, replace(administrator, role=UserRole.MODERATOR)]

    with pytest.raises(AccessDeniedError):
        await delete.execute(_REQUEST)

    users.delete.assert_not_awaited()
    sessions.revoke_all.assert_not_awaited()
    tx.rollback.assert_awaited_once()


# UNIT-76
async def test_delete_user_keeps_sessions_when_account_is_referenced(
    deletion: _DeleteUserFixture,
    target_user: User,
) -> None:
    delete: DeleteUser
    users: NonCallableMagicMock
    sessions: NonCallableMagicMock
    tx: NonCallableMagicMock
    delete, users, sessions, tx = deletion
    tx.flush.side_effect = ConflictError(entity="User", reason="is referenced by posts")

    with pytest.raises(ConflictError, match="referenced by posts"):
        await delete.execute(_REQUEST)

    users.delete.assert_awaited_once_with(target_user)
    sessions.revoke_all.assert_not_awaited()
    tx.commit.assert_not_awaited()
    tx.rollback.assert_awaited_once()


# UNIT-77
async def test_delete_user_rolls_back_if_session_revocation_fails(
    deletion: _DeleteUserFixture,
    target_user: User,
) -> None:
    delete: DeleteUser
    users: NonCallableMagicMock
    sessions: NonCallableMagicMock
    tx: NonCallableMagicMock
    delete, users, sessions, tx = deletion
    sessions.revoke_all.side_effect = RuntimeError("session store unavailable")

    with pytest.raises(RuntimeError, match="session store unavailable"):
        await delete.execute(_REQUEST)

    users.delete.assert_awaited_once_with(target_user)
    tx.commit.assert_not_awaited()
    tx.rollback.assert_awaited_once()


# UNIT-78
async def test_delete_user_rolls_back_if_commit_fails_after_session_revocation(
    deletion: _DeleteUserFixture,
    target_user: User,
) -> None:
    delete: DeleteUser
    users: NonCallableMagicMock
    sessions: NonCallableMagicMock
    tx: NonCallableMagicMock
    delete, users, sessions, tx = deletion
    tx.commit.side_effect = RuntimeError("account commit failed")

    with pytest.raises(RuntimeError, match="account commit failed"):
        await delete.execute(_REQUEST)

    users.delete.assert_awaited_once_with(target_user)
    sessions.revoke_all.assert_awaited_once_with(_TARGET_ID)
    tx.rollback.assert_awaited_once()
