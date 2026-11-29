import hashlib
from typing import TYPE_CHECKING, Final, override

from kop.application.dto.base import DTO
from kop.application.dto.views.media import MediaView
from kop.application.errors.media import MediaTooLargeError, UnsupportedMediaError
from kop.application.interfaces.auth.identity_provider import IIdentityProvider
from kop.application.interfaces.common.clock import IClock
from kop.application.interfaces.common.id_generator import IIdGenerator
from kop.application.interfaces.common.interactor import Interactor
from kop.application.interfaces.common.transaction_manager import AbstractTransactionManager
from kop.application.interfaces.media.image_inspector import IImageInspector, ImageInfo
from kop.application.interfaces.repositories.media import IMediaRepository
from kop.application.interfaces.storage.media_storage import IMediaStorage
from kop.application.services.access import AccessService
from kop.domain.entities.media_asset import MediaAsset, StorageKey
from kop.domain.enums.permission import Permission
from kop.domain.identifiers import MediaId


if TYPE_CHECKING:
    from datetime import datetime

    from kop.domain.entities.user import User


_MAX_FILENAME_LENGTH: Final[int] = 255
_STORAGE_KEY_TEMPLATE: Final[str] = "{created_at:%Y/%m}/{media_id}.{extension}"


class UploadImageRequest(DTO):
    data: bytes
    filename: str | None = None


class UploadImageResponse(DTO):
    media: MediaView


class UploadImage(Interactor[UploadImageRequest, UploadImageResponse]):
    def __init__(
        self,
        *,
        access: AccessService,
        identity_provider: IIdentityProvider,
        media_repository: IMediaRepository,
        media_storage: IMediaStorage,
        image_inspector: IImageInspector,
        id_generator: IIdGenerator[MediaId],
        clock: IClock,
        transaction_manager: AbstractTransactionManager,
        max_size_bytes: int,
    ) -> None:
        self._access: AccessService = access
        self._idp: IIdentityProvider = identity_provider
        self._media_repo: IMediaRepository = media_repository
        self._storage: IMediaStorage = media_storage
        self._inspector: IImageInspector = image_inspector
        self._id_gen: IIdGenerator[MediaId] = id_generator
        self._clock: IClock = clock
        self._txm: AbstractTransactionManager = transaction_manager
        self._max_size_bytes: int = max_size_bytes

    @override
    async def execute(self, request: UploadImageRequest) -> UploadImageResponse:
        actor: User = await self._idp.get_current_user()
        self._access.require(actor, Permission.MANAGE_MEDIA)

        if not request.data:
            raise UnsupportedMediaError(reason="the file is empty")
        if len(request.data) > self._max_size_bytes:
            raise MediaTooLargeError(limit_bytes=self._max_size_bytes)

        info: ImageInfo = await self._inspector.inspect(request.data)

        media_id: MediaId = self._id_gen.generate()
        now: datetime = self._clock.now()
        key_value: str = _STORAGE_KEY_TEMPLATE.format(
            created_at=now,
            media_id=media_id,
            extension=info.format.extension,
        )
        storage_key: StorageKey = StorageKey(key_value)
        checksum: bytes = hashlib.sha256(request.data).digest()
        original_filename: str | None = _display_name(request.filename)
        asset = MediaAsset(
            id=media_id,
            storage_key=storage_key,
            format=info.format,
            size_bytes=len(request.data),
            width=info.width,
            height=info.height,
            checksum=checksum,
            original_filename=original_filename,
            uploaded_by=actor.id,
            created_at=now,
        )

        await self._storage.save(asset.storage_key, request.data)
        try:
            await self._media_repo.add(asset)
            await self._txm.commit()
        except BaseException:
            await self._storage.delete(asset.storage_key)
            raise

        media_view: MediaView = MediaView.from_domain(asset)
        return UploadImageResponse(media=media_view)


def _display_name(filename: str | None) -> str | None:
    if not filename:
        return None
    name: str = filename.replace("\\", "/").rsplit("/", 1)[-1].strip()
    return name[:_MAX_FILENAME_LENGTH] or None
