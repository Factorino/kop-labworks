from dishka import BaseScope, Provider, Scope, provide
from dishka.dependency_source import CompositeDependencySource

from kop.application.interfaces.common.clock import IClock
from kop.application.interfaces.common.id_generator import IIdGenerator
from kop.application.interfaces.common.slug_generator import ISlugGenerator
from kop.application.services.access import AccessService
from kop.domain.identifiers import MediaId, PostId, UserId
from kop.domain.services.permission import PermissionService
from kop.infrastructure.common.clock import SystemClock
from kop.infrastructure.common.id_generator import UUIDv7Generator
from kop.infrastructure.common.slug_generator import TransliterationSlugGenerator


class CommonProvider(Provider):
    scope: BaseScope | None = Scope.APP

    clock: CompositeDependencySource = provide(SystemClock, provides=IClock)
    access: CompositeDependencySource = provide(AccessService)
    slug_generator: CompositeDependencySource = provide(
        TransliterationSlugGenerator, provides=ISlugGenerator
    )

    @provide
    def permissions(self) -> PermissionService:
        return PermissionService()

    @provide
    def post_ids(self) -> IIdGenerator[PostId]:
        return UUIDv7Generator[PostId]()

    @provide
    def media_ids(self) -> IIdGenerator[MediaId]:
        return UUIDv7Generator[MediaId]()

    @provide
    def user_ids(self) -> IIdGenerator[UserId]:
        return UUIDv7Generator[UserId]()
