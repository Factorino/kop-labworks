from dishka import AsyncContainer, make_async_container
from dishka.integrations.fastapi import FastapiProvider

from kop.main.config import Config
from kop.main.di.base import AdapterSettings, ApplicationServices, config_context
from kop.main.di.delivery import DeliveryAdaptersProvider, DeliveryApiProvider
from kop.main.di.http import HTTPProvider
from kop.main.di.interactors import (
    AuthInteractorsProvider,
    PostInteractorsProvider,
    PublicInteractorsProvider,
    UserInteractorsProvider,
)
from kop.main.di.media import MediaProvider
from kop.main.di.readers import ReadersProvider
from kop.main.di.repositories import RepositoriesProvider
from kop.main.di.runtime import RuntimeProvider
from kop.main.di.system import SystemProvider


def create_container(config: Config) -> AsyncContainer:
    return make_async_container(
        FastapiProvider(),
        RuntimeProvider(),
        AdapterSettings(),
        ApplicationServices(),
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
        DeliveryApiProvider(),
        context=config_context(config),
    )
