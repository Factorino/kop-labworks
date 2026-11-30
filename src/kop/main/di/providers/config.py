from dishka import BaseScope, Provider, Scope, from_context
from dishka.dependency_source import CompositeDependencySource

from kop.main.config.api import APIConfig
from kop.main.config.auth import PasswordConfig, SessionConfig
from kop.main.config.channels import ChannelsConfig
from kop.main.config.config import Config
from kop.main.config.database import DatabaseConfig
from kop.main.config.delivery import DeliveryConfig
from kop.main.config.media import MediaConfig
from kop.main.config.rabbitmq import RabbitMQConfig
from kop.main.config.redis import RedisConfig
from kop.main.config.security import SecurityConfig


class ConfigProvider(Provider):
    scope: BaseScope | None = Scope.APP

    configs: CompositeDependencySource = (
        from_context(Config)
        + from_context(APIConfig)
        + from_context(ChannelsConfig)
        + from_context(DatabaseConfig)
        + from_context(DeliveryConfig)
        + from_context(MediaConfig)
        + from_context(PasswordConfig)
        + from_context(RabbitMQConfig)
        + from_context(RedisConfig)
        + from_context(SecurityConfig)
        + from_context(SessionConfig)
    )
