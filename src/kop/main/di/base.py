from typing import Any

from dishka import BaseScope, Provider, Scope, from_context, provide

from kop.application.interfaces.common.id_generator import IIdGenerator
from kop.application.interfaces.common.slug_generator import ISlugGenerator
from kop.application.services.access import AccessService
from kop.domain.identifiers import MediaId, PostId
from kop.domain.services.permission import PermissionService
from kop.infrastructure.common.id_generator import UUIDv7Generator
from kop.infrastructure.common.slug_generator import TransliterationSlugGenerator
from kop.main.config import (
    ChannelsConfig,
    Config,
    DeliveryConfig,
    MediaConfig,
    RabbitMQConfig,
    SecurityConfig,
)


def config_context(config: Config) -> dict[type[Any], Any]:
    """Share a single set of resolved settings across the process providers."""
    return {
        Config: config,
        ChannelsConfig: config.channels,
        DeliveryConfig: config.delivery,
        MediaConfig: config.media,
        RabbitMQConfig: config.rabbitmq,
        SecurityConfig: config.security,
    }


class AdapterSettings(Provider):
    scope: BaseScope | None = Scope.APP

    channels = from_context(ChannelsConfig)
    delivery = from_context(DeliveryConfig)
    media = from_context(MediaConfig)
    rabbitmq = from_context(RabbitMQConfig)
    security = from_context(SecurityConfig)


class ApplicationServices(Provider):
    scope: BaseScope | None = Scope.APP

    access = provide(AccessService)
    slug_generator = provide(TransliterationSlugGenerator, provides=ISlugGenerator)

    @provide
    def permissions(self) -> PermissionService:
        return PermissionService()

    @provide
    def post_ids(self) -> IIdGenerator[PostId]:
        return UUIDv7Generator[PostId]()

    @provide
    def media_ids(self) -> IIdGenerator[MediaId]:
        return UUIDv7Generator[MediaId]()
