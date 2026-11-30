from dishka import BaseScope, Provider, Scope, provide

from kop.application.interfaces.media.image_inspector import IImageInspector
from kop.application.interfaces.storage.media_storage import IMediaStorage
from kop.infrastructure.media.pillow_inspector import PillowImageInspector
from kop.infrastructure.storage.filesystem import FileSystemMediaStorage
from kop.main.config.media import MediaConfig


class MediaProvider(Provider):
    scope: BaseScope | None = Scope.APP

    @provide
    def media_storage(self, config: MediaConfig) -> IMediaStorage:
        return FileSystemMediaStorage(config.root)

    @provide
    def image_inspector(self, config: MediaConfig) -> IImageInspector:
        return PillowImageInspector(max_pixels=config.max_image_pixels)
