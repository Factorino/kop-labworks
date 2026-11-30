from dishka import AsyncContainer, Provider, make_async_container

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
from kop.main.di.providers.common import CommonProvider
from kop.main.di.providers.config import ConfigProvider
from kop.main.di.providers.database import DatabaseProvider


def create_container(config: Config, *providers: Provider) -> AsyncContainer:
    context: dict[type, object] = {
        Config: config,
        APIConfig: config.api,
        ChannelsConfig: config.channels,
        DatabaseConfig: config.database,
        DeliveryConfig: config.delivery,
        MediaConfig: config.media,
        PasswordConfig: config.password,
        RabbitMQConfig: config.rabbitmq,
        RedisConfig: config.redis,
        SecurityConfig: config.security,
        SessionConfig: config.session,
    }
    return make_async_container(
        ConfigProvider(),
        CommonProvider(),
        DatabaseProvider(),
        *providers,
        context=context,
    )
