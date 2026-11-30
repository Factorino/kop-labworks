from typing import TYPE_CHECKING, Annotated

from fastapi import Depends, Request
from fastapi.security import APIKeyCookie, APIKeyHeader

from kop.presentation.api.security.csrf import CSRF_HEADER_NAME, CsrfProtector
from kop.presentation.api.security.session_cookie import SESSION_COOKIE_NAME, SessionCookie


if TYPE_CHECKING:
    from dishka import AsyncContainer


# Documentation only: they declare the cookie and the header in OpenAPI.
_session_scheme = APIKeyCookie(
    name=SESSION_COOKIE_NAME,
    auto_error=False,
    description="Session cookie set by POST /auth/login",
)
_csrf_scheme = APIKeyHeader(
    name=CSRF_HEADER_NAME,
    auto_error=False,
    description="CSRF token returned by POST /auth/login and GET /auth/me",
)

SessionAuth = Annotated[str | None, Depends(_session_scheme)]


async def _protector(request: Request) -> CsrfProtector:
    container: AsyncContainer = request.state.dishka_container
    return await container.get(CsrfProtector)


# Applied to whole routers so a new route cannot miss it.
async def require_csrf(
    request: Request,
    _token: Annotated[str | None, Depends(_csrf_scheme)],
) -> None:
    container: AsyncContainer = request.state.dishka_container
    cookie: SessionCookie = await container.get(SessionCookie)
    (await _protector(request)).verify(request, cookie.read(request))


# No session yet at login, but a foreign page must not sign a visitor in.
async def require_trusted_origin(request: Request) -> None:
    (await _protector(request)).verify_origin(request)
