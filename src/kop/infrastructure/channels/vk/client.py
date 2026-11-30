import asyncio
import time
from typing import Any, Final

import httpx
import orjson

from kop.application.errors.channel import (
    ChannelAuthError,
    ChannelPermanentError,
    ChannelRateLimitedError,
    ChannelTransientError,
)
from kop.domain.errors.base import error


_HTTP_SERVER_ERROR: Final[int] = 500

_TRANSIENT_CODES: Final[frozenset[int]] = frozenset({1, 10})
_AUTH_CODES: Final[frozenset[int]] = frozenset({5, 7, 15, 17, 28, 203, 210, 214})
_RATE_LIMIT_SECONDS: Final[dict[int, int]] = {6: 1, 9: 60, 29: 3600}

COMMUNITY_AUTH_UNAVAILABLE: Final[int] = 27

type UploadedFile = tuple[str, bytes, str]


@error
class VkApiError(ChannelPermanentError):
    vk_code: int


class RequestLimiter:
    """Spaces out calls made with one token, below VK's per-second limit."""

    def __init__(self, per_second: float) -> None:
        self._interval: float = 1 / per_second
        self._lock: asyncio.Lock = asyncio.Lock()
        self._next_at: float = 0

    async def wait(self) -> None:
        async with self._lock:
            now: float = time.monotonic()
            if self._next_at > now:
                await asyncio.sleep(self._next_at - now)
            self._next_at = max(now, self._next_at) + self._interval


class VkApiClient:
    """Send tokens via Authorization to keep them out of URLs and echoed parameters."""

    def __init__(
        self,
        http: httpx.AsyncClient,
        *,
        base_url: str,
        version: str,
        token: str,
        timeout: float,
        limiter: RequestLimiter,
    ) -> None:
        self._http: httpx.AsyncClient = http
        self._base_url: str = base_url.rstrip("/")
        self._version: str = version
        self._token: str = token
        self._timeout: float = timeout
        self._limiter: RequestLimiter = limiter

    async def call(self, method: str, **params: Any) -> Any:
        await self._limiter.wait()
        data: dict[str, str] = {
            key: _form_value(value) for key, value in params.items() if value is not None
        }
        try:
            response: httpx.Response = await self._http.post(
                f"{self._base_url}/{method}",
                data={**data, "v": self._version},
                headers={"Authorization": f"Bearer {self._token}"},
                timeout=self._timeout,
            )
        except httpx.TransportError as error:
            raise ChannelTransientError(
                detail=f"{method}: network error ({type(error).__name__})",
            ) from None

        body: Any = _json(response)
        if isinstance(body, dict) and "response" in body:
            return body["response"]
        raise _api_error(method, response.status_code, body)

    async def upload(self, method: str, url: str, file: UploadedFile) -> dict[str, Any]:
        try:
            response: httpx.Response = await self._http.post(
                url,
                files={"photo": file},
                timeout=self._timeout,
            )
        except httpx.TransportError as error:
            raise ChannelTransientError(
                detail=f"{method}: upload failed ({type(error).__name__})",
            ) from None

        body: Any = _json(response)
        if response.status_code >= _HTTP_SERVER_ERROR:
            raise ChannelTransientError(
                detail=f"{method}: upload failed (HTTP {response.status_code})"
            )
        if not isinstance(body, dict) or "error" in body or body.get("photo") in {None, "", "[]"}:
            raise ChannelPermanentError(detail=f"{method}: the upload server rejected the image")
        return body


def _form_value(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, int | float):
        return str(value)
    return orjson.dumps(value).decode()


def _json(response: httpx.Response) -> Any:
    try:
        return orjson.loads(response.content)
    except orjson.JSONDecodeError:
        return None


def _api_error(method: str, status_code: int, body: Any) -> Exception:
    failure: Any = body.get("error") if isinstance(body, dict) else None
    if not isinstance(failure, dict):
        detail: str = f"{method}: HTTP {status_code}"
        if status_code >= _HTTP_SERVER_ERROR:
            return ChannelTransientError(detail=detail)
        return ChannelPermanentError(detail=detail)

    code: int = int(failure.get("error_code", 0))
    detail = f"{method}: [{code}] {failure.get('error_msg', 'unknown error')}"
    if code in _RATE_LIMIT_SECONDS:
        return ChannelRateLimitedError(
            detail=detail, retry_after_seconds=_RATE_LIMIT_SECONDS[code]
        )
    if code in _TRANSIENT_CODES:
        return ChannelTransientError(detail=detail)
    if code in _AUTH_CODES:
        return ChannelAuthError(detail=detail)
    return VkApiError(detail=detail, vk_code=code)
