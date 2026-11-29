from collections.abc import AsyncIterator
from hashlib import sha256
from typing import TYPE_CHECKING, Final
from unittest.mock import NonCallableMagicMock, create_autospec
from uuid import UUID

import pytest

from kop.application.commands.media.upload_image import UploadImage, UploadImageRequest
from kop.application.dto.views.media import StoredMediaView
from kop.application.errors.media import (
    MediaNotFoundError,
    MediaTooLargeError,
    UnsupportedMediaError,
)
from kop.application.interfaces.common.id_generator import IIdGenerator
from kop.application.interfaces.common.transaction_manager import AbstractTransactionManager
from kop.application.interfaces.media.image_inspector import IImageInspector, ImageInfo
from kop.application.interfaces.readers.media import IMediaReader
from kop.application.interfaces.repositories.media import IMediaRepository
from kop.application.interfaces.storage.media_storage import IMediaStorage
from kop.application.interfaces.system.dependency_probe import IDependencyProbe
from kop.application.queries.media.get_media_file import GetMediaFile, GetMediaFileRequest
from kop.application.queries.system.check_readiness import CheckReadiness
from kop.application.services.access import AccessService
from kop.domain.enums.image_format import ImageFormat
from kop.domain.identifiers import MediaId


if TYPE_CHECKING:
    from kop.application.commands.media.upload_image import UploadImageResponse
    from kop.application.queries.media.get_media_file import GetMediaFileResponse
    from kop.application.queries.system.check_readiness import CheckReadinessResponse
    from kop.domain.entities.media_asset import MediaAsset


_MEDIA_ID: Final[MediaId] = MediaId(UUID(int=50))
_DATA: Final[bytes] = b"image data"


async def test_upload_validates_size_and_streams_the_saved_image(
    access: AccessService,
    identity: NonCallableMagicMock,
    clock: NonCallableMagicMock,
) -> None:
    storage: NonCallableMagicMock = create_autospec(IMediaStorage, instance=True)
    assets: NonCallableMagicMock = create_autospec(IMediaRepository, instance=True)
    inspector: NonCallableMagicMock = create_autospec(IImageInspector, instance=True)
    inspector.inspect.return_value = ImageInfo(format=ImageFormat.PNG, width=10, height=20)
    ids: NonCallableMagicMock = create_autospec(IIdGenerator, instance=True)
    ids.generate.return_value = _MEDIA_ID
    transaction_manager: NonCallableMagicMock = create_autospec(
        AbstractTransactionManager, instance=True
    )
    upload: UploadImage = UploadImage(
        access=access,
        identity_provider=identity,
        media_repository=assets,
        media_storage=storage,
        image_inspector=inspector,
        id_generator=ids,
        clock=clock,
        transaction_manager=transaction_manager,
        max_size_bytes=len(_DATA),
    )

    with pytest.raises(UnsupportedMediaError):
        await upload.execute(UploadImageRequest(data=b""))
    with pytest.raises(MediaTooLargeError):
        await upload.execute(UploadImageRequest(data=_DATA + b"!"))
    inspector.inspect.assert_not_awaited()

    request: UploadImageRequest = UploadImageRequest(data=_DATA, filename="C:\\images\\photo.png")
    result: UploadImageResponse = await upload.execute(request)

    asset: MediaAsset = assets.add.await_args.args[0]
    transaction_manager.commit.assert_awaited_once()
    transaction_manager.transaction.assert_not_called()
    assert (result.media.id, result.media.original_filename) == (_MEDIA_ID, "photo.png")
    assert result.media.checksum == sha256(_DATA).hexdigest()
    assert asset.storage_key == f"2026/01/{_MEDIA_ID}.png"
    storage.save.assert_awaited_once_with(asset.storage_key, _DATA)

    async def chunks() -> AsyncIterator[bytes]:
        yield _DATA

    reader: NonCallableMagicMock = create_autospec(IMediaReader, instance=True)
    reader.find_by_id.side_effect = [
        StoredMediaView(**result.media.model_dump(), storage_key=asset.storage_key),
        None,
    ]
    storage.open.return_value = chunks()
    stream: GetMediaFile = GetMediaFile(reader, storage)
    get_request: GetMediaFileRequest = GetMediaFileRequest(media_id=_MEDIA_ID)

    streamed: GetMediaFileResponse = await stream.execute(get_request)

    assert streamed.media == result.media
    assert [chunk async for chunk in streamed.chunks] == [_DATA]
    with pytest.raises(MediaNotFoundError):
        await stream.execute(get_request)
    storage.open.assert_awaited_once_with(asset.storage_key)

    assets.add.side_effect = RuntimeError("database rejected the asset")
    with pytest.raises(RuntimeError, match="database rejected"):
        await upload.execute(UploadImageRequest(data=_DATA))
    storage.delete.assert_awaited_once_with(asset.storage_key)
    transaction_manager.commit.assert_awaited_once()

    assets.add.side_effect = None
    storage.delete.reset_mock()
    transaction_manager.commit.side_effect = RuntimeError("commit failed")
    with pytest.raises(RuntimeError, match="commit failed"):
        await upload.execute(UploadImageRequest(data=_DATA))
    storage.delete.assert_awaited_once_with(asset.storage_key)


async def test_readiness_reports_each_dependency() -> None:
    database: NonCallableMagicMock = create_autospec(IDependencyProbe, instance=True)
    database.name = "database"
    database.is_available.return_value = True
    broker: NonCallableMagicMock = create_autospec(IDependencyProbe, instance=True)
    broker.name = "broker"
    broker.is_available.return_value = False

    result: CheckReadinessResponse = await CheckReadiness((database, broker)).execute()

    assert result.dependencies == {"database": True, "broker": False}
    assert not result.ready
    database.is_available.assert_awaited_once()
    broker.is_available.assert_awaited_once()
