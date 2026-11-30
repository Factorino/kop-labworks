from typing import Any, Final

import httpx
import orjson

from kop.application.errors.channel import (
    ChannelAuthError,
    ChannelPermanentError,
    ChannelRateLimitedError,
    ChannelTransientError,
)


_DEFAULT_RETRY_AFTER_SECONDS: Final[int] = 5

_HTTP_TOO_MANY_REQUESTS: Final[int] = 429
_HTTP_SERVER_ERROR: Final[int] = 500
_AUTH_ERROR_CODES: Final[frozenset[int]] = frozenset({401, 403})

type UploadedFile = tuple[str, bytes, str]


class TelegramBotClient:
    def __init__(self, http: httpx.AsyncClient, base_url: str, token: str) -> None:
        self._http: httpx.AsyncClient = http
        self._base_url: str = base_url.rstrip("/")
        self._token: str = token

    async def call(
        self,
        method: str,
        params: dict[str, Any] | None = None,
        *,
        files: dict[str, UploadedFile] | None = None,
    ) -> Any:
        url: str = f"{self._base_url}/bot{self._token}/{method}"
        try:
            if files:
                response: httpx.Response = await self._http.post(
                    url,
                    data=_multipart_fields(params or {}),
                    files=files,
                )
            else:
                response = await self._http.post(
                    url,
                    content=orjson.dumps(params or {}),
                    headers={"Content-Type": "application/json"},
                )
        except httpx.TransportError as error:
            raise ChannelTransientError(
                detail=f"{method}: network error ({type(error).__name__})",
            ) from None

        return _result(method, response)


def _multipart_fields(params: dict[str, Any]) -> dict[str, str]:
    return {
        key: value if isinstance(value, str) else orjson.dumps(value).decode()
        for key, value in params.items()
        if value is not None
    }


def _result(method: str, response: httpx.Response) -> Any:
    try:
        body: Any = orjson.loads(response.content)
    except orjson.JSONDecodeError:
        body = None

    if isinstance(body, dict) and body.get("ok") is True:
        return body.get("result")

    code: int = response.status_code
    description: str = f"HTTP {code}"
    retry_after: int = _DEFAULT_RETRY_AFTER_SECONDS
    if isinstance(body, dict):
        code = int(body.get("error_code", code))
        description = str(body.get("description", description))
        parameters: Any = body.get("parameters")
        if isinstance(parameters, dict) and "retry_after" in parameters:
            retry_after = int(parameters["retry_after"])

    detail: str = f"{method}: {description}"
    if code == _HTTP_TOO_MANY_REQUESTS:
        raise ChannelRateLimitedError(detail=detail, retry_after_seconds=retry_after)
    if code >= _HTTP_SERVER_ERROR:
        raise ChannelTransientError(detail=detail)
    if code in _AUTH_ERROR_CODES:
        raise ChannelAuthError(detail=detail)
    raise ChannelPermanentError(detail=detail)
