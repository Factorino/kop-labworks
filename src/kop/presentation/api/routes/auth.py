from typing import TYPE_CHECKING

from dishka.integrations.fastapi import DishkaRoute, FromDishka
from fastapi import APIRouter, Depends, Request, Response, status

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
from kop.application.commands.users.delete_user import DeleteUser, DeleteUserRequest
from kop.application.dto.base import DTO
from kop.application.dto.views.user import CurrentUserView
from kop.application.interfaces.auth.identity_provider import IIdentityProvider
from kop.application.interfaces.auth.session_provider import SessionClient, SessionId
from kop.application.queries.auth.get_current_user import GetCurrentUser, GetCurrentUserResponse
from kop.application.queries.auth.list_own_sessions import (
    ListOwnSessions,
    ListOwnSessionsResponse,
)
from kop.presentation.api.dependencies.security import (
    SessionAuth,
    require_csrf,
    require_trusted_origin,
)
from kop.presentation.api.security.csrf import CsrfProtector
from kop.presentation.api.security.session_cookie import SessionCookie


if TYPE_CHECKING:
    from kop.domain.entities.user import User


_MAX_USER_AGENT_LENGTH: int = 512


class LoginBody(DTO):
    username: str
    password: str


# The CSRF token goes in the body; the session token only in the cookie.
class AuthenticatedResponse(DTO):
    user: CurrentUserView
    csrf_token: str


login_router = APIRouter(
    prefix="/auth",
    tags=["Auth"],
    route_class=DishkaRoute,
    dependencies=[Depends(require_trusted_origin)],
)
router = APIRouter(
    prefix="/auth",
    tags=["Auth"],
    route_class=DishkaRoute,
    dependencies=[Depends(require_csrf)],
)


@login_router.post("/login")
async def login(
    *,
    body: LoginBody,
    request: Request,
    response: Response,
    interactor: FromDishka[Login],
    cookie: FromDishka[SessionCookie],
    csrf: FromDishka[CsrfProtector],
) -> AuthenticatedResponse:
    user_agent: str | None = request.headers.get("user-agent")
    result: LoginResponse = await interactor.execute(
        LoginRequest(
            username=body.username,
            password=body.password,
            client=SessionClient(
                user_agent=user_agent[:_MAX_USER_AGENT_LENGTH] if user_agent else None,
                ip_address=request.client.host if request.client else None,
            ),
        ),
    )
    cookie.write(response, result.session.token)
    return AuthenticatedResponse(
        user=result.user,
        csrf_token=csrf.token_for(result.session.token),
    )


@router.get("/me")
async def me(
    request: Request,
    interactor: FromDishka[GetCurrentUser],
    cookie: FromDishka[SessionCookie],
    csrf: FromDishka[CsrfProtector],
    _session: SessionAuth,
) -> AuthenticatedResponse:
    result: GetCurrentUserResponse = await interactor.execute()
    token: str = cookie.read(request) or ""
    return AuthenticatedResponse(user=result.user, csrf_token=csrf.token_for(token))


@router.patch("/me")
async def change_username(
    body: ChangeUsernameRequest,
    interactor: FromDishka[ChangeUsername],
    _session: SessionAuth,
) -> ChangeUsernameResponse:
    return await interactor.execute(body)


@router.put("/password", status_code=status.HTTP_204_NO_CONTENT)
async def change_password(
    body: ChangePasswordRequest,
    interactor: FromDishka[ChangePassword],
    _session: SessionAuth,
) -> None:
    await interactor.execute(body)


@router.get("/sessions")
async def list_sessions(
    interactor: FromDishka[ListOwnSessions],
    _session: SessionAuth,
) -> ListOwnSessionsResponse:
    return await interactor.execute()


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_session(
    session_id: SessionId,
    interactor: FromDishka[RevokeOwnSession],
    _session: SessionAuth,
) -> None:
    await interactor.execute(RevokeOwnSessionRequest(session_id=session_id))


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    response: Response,
    interactor: FromDishka[Logout],
    cookie: FromDishka[SessionCookie],
    _session: SessionAuth,
) -> None:
    await interactor.execute()
    cookie.clear(response)


@router.post("/logout-everywhere", status_code=status.HTTP_204_NO_CONTENT)
async def logout_everywhere(
    response: Response,
    interactor: FromDishka[LogoutEverywhere],
    cookie: FromDishka[SessionCookie],
    _session: SessionAuth,
) -> None:
    await interactor.execute()
    cookie.clear(response)


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
async def delete_account(
    response: Response,
    interactor: FromDishka[DeleteUser],
    identity: FromDishka[IIdentityProvider],
    cookie: FromDishka[SessionCookie],
    _session: SessionAuth,
) -> None:
    user: User = await identity.get_current_user()
    await interactor.execute(DeleteUserRequest(user_id=user.id))
    cookie.clear(response)
