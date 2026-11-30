from dataclasses import dataclass
from typing import Final, Literal

from fastapi import Request, Response


# Fixed: the OpenAPI schema needs the name before configuration is read.
SESSION_COOKIE_NAME: Final[str] = "X-Session"


@dataclass(frozen=True, slots=True)
class SessionCookie:
    """How the session token is carried by the browser.

    HttpOnly, so a script injected into the admin panel cannot read it.
    SameSite=Lax, so a cross-site form cannot make the browser send it; the
    CSRF check covers what Lax leaves open. No Domain attribute, so it is never
    shared with subdomains.
    """

    secure: bool
    max_age_seconds: int
    same_site: Literal["lax", "strict"] = "lax"

    def read(self, request: Request) -> str | None:
        return request.cookies.get(SESSION_COOKIE_NAME) or None

    def write(self, response: Response, token: str) -> None:
        response.set_cookie(
            SESSION_COOKIE_NAME,
            token,
            max_age=self.max_age_seconds,
            path="/",
            secure=self.secure,
            httponly=True,
            samesite=self.same_site,
        )

    def clear(self, response: Response) -> None:
        # Attributes must match those it was set with, or the browser keeps the cookie.
        response.delete_cookie(
            SESSION_COOKIE_NAME,
            path="/",
            secure=self.secure,
            httponly=True,
            samesite=self.same_site,
        )
