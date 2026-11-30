from dishka import BaseScope, Provider, Scope, provide
from dishka.dependency_source import CompositeDependencySource

from kop.application.interfaces.readers.channel import IChannelReader
from kop.application.interfaces.readers.delivery import IDeliveryReader
from kop.application.interfaces.readers.media import IMediaReader
from kop.application.interfaces.readers.post import IPostReader
from kop.application.interfaces.readers.public_post import IPublicPostReader
from kop.application.interfaces.readers.user import IUserReader
from kop.infrastructure.database.readers.channel import SAChannelReader
from kop.infrastructure.database.readers.delivery import SADeliveryReader
from kop.infrastructure.database.readers.media import SAMediaReader
from kop.infrastructure.database.readers.post import SAPostReader
from kop.infrastructure.database.readers.public_post import SAPublicPostReader
from kop.infrastructure.database.readers.user import SAUserReader


class ReadersProvider(Provider):
    scope: BaseScope | None = Scope.REQUEST

    user_reader: CompositeDependencySource = provide(SAUserReader, provides=IUserReader)
    post_reader: CompositeDependencySource = provide(SAPostReader, provides=IPostReader)
    public_post_reader: CompositeDependencySource = provide(
        SAPublicPostReader, provides=IPublicPostReader
    )
    media_reader: CompositeDependencySource = provide(SAMediaReader, provides=IMediaReader)
    channel_reader: CompositeDependencySource = provide(SAChannelReader, provides=IChannelReader)
    delivery_reader: CompositeDependencySource = provide(
        SADeliveryReader, provides=IDeliveryReader
    )
