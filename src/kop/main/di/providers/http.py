from dishka import BaseScope, Provider, Scope, provide
from fastapi import Request

from kop.application.interfaces.auth.identity_provider import IIdentityProvider
from kop.application.interfaces.auth.session_provider import ISessionProvider
from kop.application.interfaces.repositories.user import IUserRepository
from kop.infrastructure.auth.identity_provider import SessionIdentityProvider
from kop.main.config.auth import SessionConfig
from kop.main.config.media import MediaConfig
from kop.presentation.api.security.csrf import CsrfProtector
from kop.presentation.api.security.session_cookie import SessionCookie
from kop.presentation.api.uploads import UploadPolicy


class HTTPProvider(Provider):
    scope: BaseScope | None = Scope.APP

    @provide
    def cookie(self, config: SessionConfig) -> SessionCookie:
        return SessionCookie(
            secure=config.cookie_secure,
            max_age_seconds=int(config.absolute_ttl.total_seconds()),
        )

    @provide
    def csrf(self, config: SessionConfig) -> CsrfProtector:
        return CsrfProtector(config.read_csrf_secret(), frozenset(config.trusted_origins))

    @provide
    def upload_policy(self, config: MediaConfig) -> UploadPolicy:
        return UploadPolicy(max_bytes=config.max_upload_bytes)

    @provide(scope=Scope.REQUEST)
    def identity(
        self,
        request: Request,
        cookie: SessionCookie,
        sessions: ISessionProvider,
        users: IUserRepository,
    ) -> IIdentityProvider:
        return SessionIdentityProvider(cookie.read(request), sessions, users)
