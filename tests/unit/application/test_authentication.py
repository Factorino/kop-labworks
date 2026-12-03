# --- UNIT: Sign-in and session use cases ------------------------------------

from dataclasses import replace
from datetime import datetime, timedelta
from typing import Final
from unittest.mock import NonCallableMagicMock, create_autospec
from uuid import UUID

import pytest

from kop.application.commands.auth.change_password import ChangePassword, ChangePasswordRequest
from kop.application.commands.auth.change_username import (
    ChangeUsername,
    ChangeUsernameRequest,
    ChangeUsernameResponse,
)
from kop.application.commands.auth.login import Login, LoginRequest, LoginResponse
from kop.application.commands.auth.logout import Logout
from kop.application.commands.auth.logout_everywhere import LogoutEverywhere
from kop.application.commands.auth.revoke_own_session import (
    RevokeOwnSession,
    RevokeOwnSessionRequest,
)
from kop.application.errors.auth import (
    AccountDisabledError,
    InvalidCredentialsError,
    InvalidSessionError,
    WrongCurrentPasswordError,
)
from kop.application.errors.common import NotFoundError
from kop.application.interfaces.auth.password_hasher import IPasswordHasher
from kop.application.interfaces.auth.session_provider import (
    ISessionProvider,
    IssuedSession,
    Session,
    SessionId,
    SessionToken,
)
from kop.application.interfaces.common.transaction_manager import AbstractTransactionManager
from kop.application.interfaces.repositories.user import IUserRepository
from kop.application.queries.auth.get_current_user import GetCurrentUser
from kop.application.queries.auth.list_own_sessions import ListOwnSessions, ListOwnSessionsResponse
from kop.application.services.access import AccessService
from kop.domain.entities.user import User
from kop.domain.enums.user_status import UserStatus
from kop.domain.value_objects.password import PasswordHash, PlainPassword
from kop.domain.value_objects.username import Username


_PASSWORD: Final[str] = "Test-password1"
_NEW_PASSWORD: Final[str] = "New-password2"
_NEW_HASH: Final[PasswordHash] = PasswordHash(b"changed")
_NEW_USERNAME: Final[Username] = Username(value="renamed")


@pytest.fixture
def session(administrator: User, now: datetime) -> Session:
    return Session(
        id=SessionId(UUID(int=20)),
        user_id=administrator.id,
        created_at=now,
        last_seen_at=now,
        expires_at=now + timedelta(hours=1),
    )


# UNIT-63
async def test_login_and_password_change_keep_only_the_current_session(
    identity: NonCallableMagicMock,
    access: AccessService,
    session: Session,
    administrator: User,
    transaction_manager: AbstractTransactionManager,
) -> None:
    users: NonCallableMagicMock = create_autospec(IUserRepository, instance=True)
    users.find_by_username.return_value = administrator
    users.find_by_id.return_value = administrator
    hasher: NonCallableMagicMock = create_autospec(IPasswordHasher, instance=True)
    hasher.verify.return_value = True
    hasher.hash.return_value = _NEW_HASH
    sessions: NonCallableMagicMock = create_autospec(ISessionProvider, instance=True)
    login_session: IssuedSession = IssuedSession(session=session, token=SessionToken("test-token"))
    sessions.issue.return_value = login_session
    identity.get_current_session.return_value = session

    login: Login = Login(access, users, hasher, sessions, transaction_manager)
    request: LoginRequest = LoginRequest(username=" Administrator ", password=_PASSWORD)
    result: LoginResponse = await login.execute(request)

    assert result.session == login_session
    assert result.user.username == "administrator"

    users.find_by_username.assert_awaited_once_with(Username(value="administrator"))
    users.find_by_id.assert_awaited_once_with(administrator.id, for_update=True)
    sessions.issue.assert_awaited_once_with(administrator.id, request.client)
    assert (await GetCurrentUser(access, identity).execute()).user == result.user

    change: ChangePassword = ChangePassword(identity, users, hasher, sessions, transaction_manager)
    new_password: ChangePasswordRequest = ChangePasswordRequest(
        current_password=_PASSWORD, new_password=_NEW_PASSWORD
    )
    await change.execute(new_password)

    assert administrator.password_hash == _NEW_HASH

    hasher.hash.assert_awaited_once_with(PlainPassword(value=_NEW_PASSWORD))
    sessions.revoke_all.assert_awaited_once_with(administrator.id, keep=session.id)
    users.update.assert_awaited_once_with(administrator)


# UNIT-64
async def test_login_uses_dummy_verification_for_unknown_and_invalid_names(
    access: AccessService,
    transaction_manager: AbstractTransactionManager,
) -> None:
    users: NonCallableMagicMock = create_autospec(IUserRepository, instance=True)
    users.find_by_username.return_value = None
    hasher: NonCallableMagicMock = create_autospec(IPasswordHasher, instance=True)
    sessions: NonCallableMagicMock = create_autospec(ISessionProvider, instance=True)
    login: Login = Login(access, users, hasher, sessions, transaction_manager)

    for username in ("unknown", ""):
        with pytest.raises(InvalidCredentialsError):
            await login.execute(LoginRequest(username=username, password=_PASSWORD))

    assert hasher.verify_nothing.await_count == 2
    users.find_by_username.assert_awaited_once_with(Username(value="unknown"))
    sessions.issue.assert_not_awaited()


# UNIT-65
async def test_login_checks_password_before_revealing_that_an_account_is_blocked(
    access: AccessService,
    administrator: User,
    transaction_manager: AbstractTransactionManager,
) -> None:
    administrator.block()
    users: NonCallableMagicMock = create_autospec(IUserRepository, instance=True)
    users.find_by_username.return_value = administrator
    users.find_by_id.return_value = administrator
    hasher: NonCallableMagicMock = create_autospec(IPasswordHasher, instance=True)
    hasher.verify.side_effect = [False, True]
    sessions: NonCallableMagicMock = create_autospec(ISessionProvider, instance=True)
    login: Login = Login(access, users, hasher, sessions, transaction_manager)
    request: LoginRequest = LoginRequest(username=str(administrator.username), password=_PASSWORD)

    with pytest.raises(InvalidCredentialsError):
        await login.execute(request)
    with pytest.raises(AccountDisabledError):
        await login.execute(request)

    sessions.issue.assert_not_awaited()


# UNIT-66
@pytest.mark.parametrize("change", ["deleted-account", "changed-password", "renamed-account"])
async def test_login_checks_the_account_again_before_issuing_a_session(
    access: AccessService,
    administrator: User,
    transaction_manager: AbstractTransactionManager,
    change: str,
) -> None:
    current: dict[str, User | None] = {
        "deleted-account": None,
        "changed-password": replace(administrator, password_hash=_NEW_HASH),
        "renamed-account": replace(administrator, username=_NEW_USERNAME),
    }
    users: NonCallableMagicMock = create_autospec(IUserRepository, instance=True)
    users.find_by_username.return_value = administrator
    users.find_by_id.return_value = current[change]
    hasher: NonCallableMagicMock = create_autospec(IPasswordHasher, instance=True)
    hasher.verify.return_value = True
    sessions: NonCallableMagicMock = create_autospec(ISessionProvider, instance=True)
    login: Login = Login(access, users, hasher, sessions, transaction_manager)

    with pytest.raises(InvalidCredentialsError):
        await login.execute(LoginRequest(username=str(administrator.username), password=_PASSWORD))

    users.find_by_id.assert_awaited_once_with(administrator.id, for_update=True)
    sessions.issue.assert_not_awaited()


# UNIT-118
@pytest.mark.parametrize(
    ("change", "error"),
    [
        pytest.param("deleted-account", InvalidSessionError, id="deleted-account"),
        pytest.param("blocked-account", InvalidSessionError, id="blocked-account"),
        pytest.param("changed-password", WrongCurrentPasswordError, id="changed-password"),
    ],
)
async def test_password_change_checks_the_locked_account_before_revoking_sessions(
    *,
    identity: NonCallableMagicMock,
    administrator: User,
    session: Session,
    transaction_manager: AbstractTransactionManager,
    change: str,
    error: type[InvalidSessionError] | type[WrongCurrentPasswordError],
) -> None:
    current: dict[str, User | None] = {
        "deleted-account": None,
        "blocked-account": replace(administrator, status=UserStatus.BLOCKED),
        "changed-password": replace(administrator, password_hash=_NEW_HASH),
    }
    identity.get_current_session.return_value = session
    users: NonCallableMagicMock = create_autospec(IUserRepository, instance=True)
    users.find_by_id.return_value = current[change]
    hasher: NonCallableMagicMock = create_autospec(IPasswordHasher, instance=True)
    hasher.verify.return_value = False
    sessions: NonCallableMagicMock = create_autospec(ISessionProvider, instance=True)
    command: ChangePassword = ChangePassword(
        identity, users, hasher, sessions, transaction_manager
    )
    request: ChangePasswordRequest = ChangePasswordRequest(
        current_password=_PASSWORD, new_password=_NEW_PASSWORD
    )

    with pytest.raises(error):
        await command.execute(request)

    users.find_by_id.assert_awaited_once_with(administrator.id, for_update=True)
    if change == "changed-password":
        hasher.verify.assert_awaited_once_with(PlainPassword(value=_PASSWORD), _NEW_HASH)
    else:
        hasher.verify.assert_not_awaited()
    hasher.hash.assert_not_awaited()
    sessions.revoke_all.assert_not_awaited()
    users.update.assert_not_awaited()


# UNIT-119
@pytest.mark.parametrize("state", ["deleted-account", "blocked-account", "same-name"])
async def test_username_change_uses_locked_account_and_skips_writes_when_unneeded(
    identity: NonCallableMagicMock,
    administrator: User,
    access: AccessService,
    transaction_manager: AbstractTransactionManager,
    state: str,
) -> None:
    current: dict[str, User | None] = {
        "deleted-account": None,
        "blocked-account": replace(administrator, status=UserStatus.BLOCKED),
        "same-name": replace(administrator, username=_NEW_USERNAME),
    }
    users: NonCallableMagicMock = create_autospec(IUserRepository, instance=True)
    users.find_by_id.return_value = current[state]
    command: ChangeUsername = ChangeUsername(identity, users, access, transaction_manager)
    request: ChangeUsernameRequest = ChangeUsernameRequest(username="  RENAMED  ")

    if state == "same-name":
        result: ChangeUsernameResponse = await command.execute(request)
        assert result.user.id == administrator.id
        assert result.user.username == str(_NEW_USERNAME)
    else:
        with pytest.raises(InvalidSessionError):
            await command.execute(request)

    users.find_by_id.assert_awaited_once_with(administrator.id, for_update=True)
    users.exists_by_username.assert_not_awaited()
    users.update.assert_not_awaited()


# UNIT-67
async def test_session_commands_keep_scope_to_the_current_account(
    identity: NonCallableMagicMock,
    session: Session,
) -> None:
    identity.get_current_session.return_value = session
    sessions: NonCallableMagicMock = create_autospec(ISessionProvider, instance=True)
    sessions.list_active.return_value = [session]

    result: ListOwnSessionsResponse = await ListOwnSessions(identity, sessions).execute()

    assert result.sessions[0].id == session.id
    assert result.sessions[0].is_current

    revoke: RevokeOwnSession = RevokeOwnSession(identity, sessions)
    with pytest.raises(NotFoundError):
        await revoke.execute(RevokeOwnSessionRequest(session_id=SessionId(UUID(int=99))))
    sessions.revoke.assert_not_awaited()

    await revoke.execute(RevokeOwnSessionRequest(session_id=session.id))
    sessions.revoke.assert_awaited_once_with(session.id)

    sessions.revoke.reset_mock()
    await Logout(identity, sessions).execute()
    sessions.revoke.assert_awaited_once_with(session.id)

    await LogoutEverywhere(identity, sessions).execute()
    sessions.revoke_all.assert_awaited_once_with(session.user_id)
