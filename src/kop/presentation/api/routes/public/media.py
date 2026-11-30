from dishka.integrations.fastapi import DishkaRoute, FromDishka
from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from kop.application.queries.media.get_media_file import (
    GetMediaFile,
    GetMediaFileRequest,
    GetMediaFileResponse,
)
from kop.domain.identifiers import MediaId


router = APIRouter(prefix="/public/media", tags=["Public: media"], route_class=DishkaRoute)


@router.get("/{media_id}", response_class=StreamingResponse)
async def get_media(
    media_id: MediaId,
    interactor: FromDishka[GetMediaFile],
) -> StreamingResponse:
    result: GetMediaFileResponse = await interactor.execute(GetMediaFileRequest(media_id=media_id))
    headers: dict[str, str] = {
        "Content-Length": str(result.media.size_bytes),
        "Cache-Control": "public, max-age=31536000, immutable",
        "ETag": f'"{result.media.checksum}"',
        "X-Content-Type-Options": "nosniff",
        "Content-Disposition": "inline",
    }
    return StreamingResponse(
        result.chunks,
        media_type=result.media.mime_type,
        headers=headers,
    )
