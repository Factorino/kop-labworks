"""Resolve backend settings for local tooling and the application."""

from contextvars import ContextVar, Token
import os
from pathlib import Path
from typing import ClassVar, Final, Self, override

from pydantic import Field, model_validator
from pydantic_settings import (
    BaseSettings,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
    TomlConfigSettingsSource,
)

from kop.main.config.api import APIConfig
from kop.main.config.auth import PasswordConfig, SessionConfig
from kop.main.config.channels import ChannelsConfig
from kop.main.config.database import DatabaseConfig
from kop.main.config.delivery import DeliveryConfig
from kop.main.config.logging import LoggingConfig
from kop.main.config.media import MediaConfig
from kop.main.config.rabbitmq import RabbitMQConfig
from kop.main.config.redis import RedisConfig
from kop.main.config.security import SecurityConfig
from kop.main.config.server import ServerConfig
from kop.main.config.service import Environment, ServiceConfig


CONFIG_FILE_VARIABLE: Final[str] = "CONFIG_FILE"
DEFAULT_CONFIG_FILE: Final[Path] = Path(".config/settings.toml")

# Pydantic's source hook does not receive the arguments to load().
_CONFIG_PATH: Final[ContextVar[Path | None]] = ContextVar("config_path")


class Config(BaseSettings):
    model_config: ClassVar[SettingsConfigDict] = SettingsConfigDict(
        frozen=True,
        extra="forbid",
        hide_input_in_errors=True,
        env_prefix="APP__",
        env_nested_delimiter="__",
        nested_model_default_partial_update=True,
    )

    service: ServiceConfig = Field(default_factory=ServiceConfig)
    logging: LoggingConfig = Field(default_factory=LoggingConfig)
    database: DatabaseConfig = Field(default_factory=DatabaseConfig)
    redis: RedisConfig = Field(default_factory=RedisConfig)
    rabbitmq: RabbitMQConfig = Field(default_factory=RabbitMQConfig)
    password: PasswordConfig = Field(default_factory=PasswordConfig)
    server: ServerConfig = Field(default_factory=ServerConfig)
    api: APIConfig = Field(default_factory=APIConfig)
    session: SessionConfig = Field(default_factory=SessionConfig)
    media: MediaConfig = Field(default_factory=MediaConfig)
    channels: ChannelsConfig = Field(default_factory=ChannelsConfig)
    security: SecurityConfig = Field(default_factory=SecurityConfig)
    delivery: DeliveryConfig = Field(default_factory=DeliveryConfig)

    @classmethod
    def load(cls, *, path: str | Path | None = None) -> Self:
        token: Token[Path | None] = _CONFIG_PATH.set(_resolve_path(path))
        try:
            return cls()
        finally:
            _CONFIG_PATH.reset(token)

    @classmethod
    @override
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        try:
            path: Path | None = _CONFIG_PATH.get()
        except LookupError:
            path = _resolve_path(None)

        sources: tuple[PydanticBaseSettingsSource, ...] = (init_settings, env_settings)
        if path is None:
            return sources

        return (*sources, TomlConfigSettingsSource(settings_cls, toml_file=path))

    @model_validator(mode="after")
    def _validate_production(self) -> Self:
        if self.service.environment is Environment.PRODUCTION:
            if self.server.reload:
                raise ValueError("server.reload must be off in production")
            if not self.session.cookie_secure:
                raise ValueError("session.cookie_secure must be on in production")
        return self


def _resolve_path(path: str | Path | None) -> Path | None:
    requested: str | Path | None = (
        path if path is not None else os.environ.get(CONFIG_FILE_VARIABLE)
    )
    if requested is None:
        return DEFAULT_CONFIG_FILE if DEFAULT_CONFIG_FILE.is_file() else None

    resolved: Path = Path(requested)
    if not resolved.is_file():
        raise ValueError(f"Configuration file not found at {resolved}")

    return resolved
