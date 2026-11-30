from dishka import AsyncContainer
from dishka.integrations.fastapi import FastapiProvider

from kop.main.config.config import Config
from kop.main.di.container import create_container as assemble_container
from kop.main.di.providers.auth import AuthProvider
from kop.main.di.providers.delivery import (
    DeliveryAdaptersProvider,
    DeliveryApiProvider,
    PublishingProvider,
)
from kop.main.di.providers.http import HTTPProvider
from kop.main.di.providers.interactors import (
    AuthInteractorsProvider,
    PostInteractorsProvider,
    PublicInteractorsProvider,
    UserInteractorsProvider,
)
from kop.main.di.providers.media import MediaProvider
from kop.main.di.providers.readers import ReadersProvider
from kop.main.di.providers.repositories import RepositoriesProvider
from kop.main.di.providers.system import SystemProvider


def create_container(config: Config) -> AsyncContainer:
    return assemble_container(
        config,
        FastapiProvider(),
        AuthProvider(),
        HTTPProvider(),
        RepositoriesProvider(),
        ReadersProvider(),
        MediaProvider(),
        SystemProvider(),
        AuthInteractorsProvider(),
        UserInteractorsProvider(),
        PostInteractorsProvider(),
        PublicInteractorsProvider(),
        DeliveryAdaptersProvider(),
        PublishingProvider(),
        DeliveryApiProvider(),
    )
