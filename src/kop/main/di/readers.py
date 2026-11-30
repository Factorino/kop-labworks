from dishka import BaseScope, Provider, Scope, provide
from sqlalchemy.ext.asyncio import AsyncSession

from kop.application.interfaces.readers.media import IMediaReader
from kop.application.interfaces.readers.post import IPostReader
from kop.application.interfaces.readers.public_post import IPublicPostReader
from kop.application.interfaces.readers.user import IUserReader
from kop.infrastructure.database.readers.media import SAMediaReader
from kop.infrastructure.database.readers.post import SAPostReader
from kop.infrastructure.database.readers.public_post import SAPublicPostReader
from kop.infrastructure.database.readers.user import SAUserReader


class ReadersProvider(Provider):
    scope: BaseScope | None = Scope.REQUEST

    @provide
    def user_reader(self, session: AsyncSession) -> IUserReader:
        return SAUserReader(session)

    @provide
    def post_reader(self, session: AsyncSession) -> IPostReader:
        return SAPostReader(session)

    @provide
    def public_post_reader(self, session: AsyncSession) -> IPublicPostReader:
        return SAPublicPostReader(session)

    @provide
    def media_reader(self, session: AsyncSession) -> IMediaReader:
        return SAMediaReader(session)
