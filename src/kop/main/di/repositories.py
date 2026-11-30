from dishka import BaseScope, Provider, Scope, provide
from sqlalchemy.ext.asyncio import AsyncSession

from kop.application.interfaces.repositories.media import IMediaRepository
from kop.application.interfaces.repositories.post import IPostRepository
from kop.infrastructure.database.repositories.media import SAMediaRepository
from kop.infrastructure.database.repositories.post import SAPostRepository


class RepositoriesProvider(Provider):
    scope: BaseScope | None = Scope.REQUEST

    @provide
    def post_repository(self, session: AsyncSession) -> IPostRepository:
        return SAPostRepository(session)

    @provide
    def media_repository(self, session: AsyncSession) -> IMediaRepository:
        return SAMediaRepository(session)
