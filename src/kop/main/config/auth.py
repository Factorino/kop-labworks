from datetime import timedelta
from pathlib import Path
from typing import Annotated, Self

from pydantic import Field, PositiveInt, SecretStr, model_validator

from kop.main.config.base import BaseConfig
from kop.main.config.secrets import DEFAULT_CSRF_SECRET, read_optional_secret


class PasswordConfig(BaseConfig):
    rounds: Annotated[int, Field(ge=4, le=31)] = 12
    pepper: SecretStr | None = None
    pepper_file: Path | None = None

    def read_pepper(self) -> bytes:
        return (read_optional_secret(self.pepper, self.pepper_file) or "").encode()


class SessionConfig(BaseConfig):
    idle_ttl_minutes: PositiveInt = 720
    absolute_ttl_hours: PositiveInt = 168
    touch_interval_seconds: PositiveInt = 60
    cookie_secure: bool = True
    trusted_origins: tuple[str, ...] = ()
    csrf_secret: SecretStr | None = None
    csrf_secret_file: Path = DEFAULT_CSRF_SECRET

    @property
    def idle_ttl(self) -> timedelta:
        return timedelta(minutes=self.idle_ttl_minutes)

    @property
    def absolute_ttl(self) -> timedelta:
        return timedelta(hours=self.absolute_ttl_hours)

    @property
    def touch_interval(self) -> timedelta:
        return timedelta(seconds=self.touch_interval_seconds)

    def read_csrf_secret(self) -> bytes:
        value: str | None = read_optional_secret(self.csrf_secret, self.csrf_secret_file)
        if value is None or len(value.encode()) < 32:
            raise ValueError("The CSRF secret must contain at least 32 bytes")
        return value.encode()

    @model_validator(mode="after")
    def _validate_session(self) -> Self:
        if not self.touch_interval < self.idle_ttl <= self.absolute_ttl:
            raise ValueError("Session lifetimes must satisfy touch interval < idle <= absolute")
        if "*" in self.trusted_origins:
            raise ValueError("Session origins must be listed explicitly")
        return self
