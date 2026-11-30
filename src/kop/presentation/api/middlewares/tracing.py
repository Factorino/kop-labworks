from collections.abc import Awaitable, Callable
from time import perf_counter
from typing import override
from uuid import uuid4

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response
from starlette.types import ASGIApp
import structlog

from kop.presentation.api.errors import MissingTraceIdError
from kop.presentation.api.handlers.error import error_handler


_logger = structlog.stdlib.get_logger(__name__)


class TracingMiddleware(BaseHTTPMiddleware):
    def __init__(
        self,
        app: ASGIApp,
        header: str,
        required: bool,
        untraced_paths: frozenset[str],
    ) -> None:
        super().__init__(app)
        self._header = header
        self._required = required
        self._untraced_paths = untraced_paths

    @override
    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        if request.method == "OPTIONS" or request.url.path in self._untraced_paths:
            return await call_next(request)

        trace_id = request.headers.get(self._header)
        if not trace_id and self._required:
            return await error_handler(request, MissingTraceIdError(header=self._header))
        trace_id = trace_id or uuid4().hex
        with structlog.contextvars.bound_contextvars(trace_id=trace_id):
            start = perf_counter()
            response = await call_next(request)
            _logger.info(
                "request.finished",
                method=request.method,
                path=request.url.path,
                status_code=response.status_code,
                duration_ms=round((perf_counter() - start) * 1000, 2),
            )
        response.headers[self._header] = trace_id
        return response
