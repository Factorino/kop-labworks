from dishka import BaseScope, Provider, Scope, provide
from dishka.dependency_source import CompositeDependencySource

from kop.application.interfaces.repositories.channel import IChannelRepository
from kop.application.interfaces.repositories.media import IMediaRepository
from kop.application.interfaces.repositories.post import IPostRepository
from kop.application.interfaces.repositories.post_target import IPostTargetRepository
from kop.application.interfaces.repositories.user import IUserRepository
from kop.infrastructure.database.repositories.channel import SAChannelRepository
from kop.infrastructure.database.repositories.media import SAMediaRepository
from kop.infrastructure.database.repositories.post import SAPostRepository
from kop.infrastructure.database.repositories.post_target import SAPostTargetRepository
from kop.infrastructure.database.repositories.user import SAUserRepository


class RepositoriesProvider(Provider):
    scope: BaseScope | None = Scope.REQUEST

    user_repository: CompositeDependencySource = provide(
        SAUserRepository, provides=IUserRepository
    )
    post_repository: CompositeDependencySource = provide(
        SAPostRepository, provides=IPostRepository
    )
    media_repository: CompositeDependencySource = provide(
        SAMediaRepository, provides=IMediaRepository
    )
    channel_repository: CompositeDependencySource = provide(
        SAChannelRepository, provides=IChannelRepository
    )
    target_repository: CompositeDependencySource = provide(
        SAPostTargetRepository, provides=IPostTargetRepository
    )
