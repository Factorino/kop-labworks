from dishka.integrations.fastapi import DishkaRoute, FromDishka
from fastapi import APIRouter, Depends, UploadFile, status

from kop.application.commands.media.upload_image import (
    UploadImage,
    UploadImageRequest,
    UploadImageResponse,
)
from kop.presentation.api.dependencies.security import SessionAuth, require_csrf
from kop.presentation.api.uploads import UploadPolicy


router = APIRouter(
    prefix="/admin/media",
    tags=["Admin: media"],
    route_class=DishkaRoute,
    dependencies=[Depends(require_csrf)],
)


@router.post("", status_code=status.HTTP_201_CREATED)
async def upload_image(
    file: UploadFile,
    interactor: FromDishka[UploadImage],
    policy: FromDishka[UploadPolicy],
    _session: SessionAuth,
) -> UploadImageResponse:
    data: bytes = await file.read(policy.read_size)
    return await interactor.execute(UploadImageRequest(data=data, filename=file.filename))
