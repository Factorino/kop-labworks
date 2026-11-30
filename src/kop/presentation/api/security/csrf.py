import base64
import hashlib
import hmac
from typing import ClassVar, Final

from fastapi import Request

from kop.presentation.api.errors import CsrfValidationError


CSRF_HEADER_NAME: Final[str] = "X-CSRF-Token"


class CsrfProtector:
    """Proof that a state-changing request was sent by the admin panel.

    Two independent checks. The Origin header, when the browser sends one,
    must be this API or a trusted origin. And a request carrying a session
    cookie must also carry a token derived from that cookie, which only a page
    able to read the API's responses can have obtained.

    The token is an HMAC of the session token, so nothing has to be stored and
    it changes whenever the session does.
    """

    _SAFE_METHODS: ClassVar[frozenset[str]] = frozenset({"GET", "HEAD", "OPTIONS"})

    def __init__(self, secret: bytes, trusted_origins: frozenset[str]) -> None:
        self._secret: bytes = secret
        self._trusted_origins: frozenset[str] = trusted_origins

    def token_for(self, session_token: str) -> str:
        digest: bytes = hmac.new(self._secret, session_token.encode(), hashlib.sha256).digest()
        return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()

    def verify_origin(self, request: Request) -> None:
        if request.method in self._SAFE_METHODS:
            return

        # Absent outside browsers, which cannot carry a CSRF attack.
        origin: str | None = request.headers.get("origin")
        if origin is None:
            return

        own: str = f"{request.url.scheme}://{request.url.netloc}"
        if origin != own and origin not in self._trusted_origins:
            raise CsrfValidationError(reason=f"origin '{origin}' is not trusted")

    def verify(self, request: Request, session_token: str | None) -> None:
        self.verify_origin(request)
        if request.method in self._SAFE_METHODS or session_token is None:
            return

        sent: str | None = request.headers.get(CSRF_HEADER_NAME)
        if sent is None:
            raise CsrfValidationError(reason=f"the {CSRF_HEADER_NAME} header is missing")
        if not sent.isascii() or not hmac.compare_digest(sent, self.token_for(session_token)):
            raise CsrfValidationError(reason="the token does not match the session")
