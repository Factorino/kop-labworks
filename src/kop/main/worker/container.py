from dishka import AsyncContainer

from kop.main.config.config import Config
from kop.main.di.container import create_container as assemble_container
from kop.main.di.providers.broker import BrokerProvider
from kop.main.di.providers.delivery import (
    DeliveryAdaptersProvider,
    PublishingProvider,
    WorkerProvider,
)
from kop.main.di.providers.media import MediaProvider
from kop.main.di.providers.repositories import RepositoriesProvider


def create_container(config: Config) -> AsyncContainer:
    return assemble_container(
        config,
        MediaProvider(),
        RepositoriesProvider(),
        DeliveryAdaptersProvider(),
        PublishingProvider(),
        BrokerProvider(),
        WorkerProvider(),
    )
