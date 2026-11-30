from pydantic import NonNegativeInt, PositiveFloat

from kop.main.config.base import BaseConfig, Name


class APIConfig(BaseConfig):
    docs_enabled: bool = True
    trace_header: Name = "X-Trace-Id"
    require_trace_id: bool = False
    readiness_timeout_seconds: PositiveFloat = 1.0
    cors_max_age_seconds: NonNegativeInt = 600

    @property
    def docs_url(self) -> str | None:
        return "/docs" if self.docs_enabled else None

    @property
    def redoc_url(self) -> str | None:
        return "/redoc" if self.docs_enabled else None

    @property
    def openapi_url(self) -> str | None:
        return "/openapi.json" if self.docs_enabled else None
