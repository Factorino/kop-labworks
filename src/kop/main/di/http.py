from dishka import Provider, Scope, provide
from fastapi import Request

from kop.application.interfaces.auth.identity_provider import IIdentityProvider
from kop.application.interfaces.auth.session_provider import ISessionProvider
from kop.application.interfaces.repositories.user import IUserRepository
from kop.infrastructure.auth.identity_provider import SessionIdentityProvider
from kop.main.config import Config
from kop.presentation.api.security.csrf import CsrfProtector
from kop.presentation.api.security.session_cookie import SessionCookie
from kop.presentation.api.uploads import UploadPolicy


class HTTPProvider(Provider):
    @provide(scope=Scope.APP)
    def cookie(self, config: Config) -> SessionCookie:
        return SessionCookie(
            secure=config.session.cookie_secure,
            max_age_seconds=int(config.session.absolute_ttl.total_seconds()),
        )

    @provide(scope=Scope.APP)
    def csrf(self, config: Config) -> CsrfProtector:
        return CsrfProtector(
            config.session.read_csrf_secret(), frozenset(config.session.trusted_origins)
        )

    @provide(scope=Scope.APP)
    def upload_policy(self, config: Config) -> UploadPolicy:
        return UploadPolicy(max_bytes=config.media.max_upload_bytes)

    @provide(scope=Scope.REQUEST)
    def identity(
        self,
        request: Request,
        cookie: SessionCookie,
        sessions: ISessionProvider,
        users: IUserRepository,
    ) -> IIdentityProvider:
        return SessionIdentityProvider(cookie.read(request), sessions, users)
