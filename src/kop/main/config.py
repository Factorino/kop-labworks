"""Resolve backend settings for local tooling and the application."""

from contextvars import ContextVar
import os
from pathlib import Path
from typing import Annotated, ClassVar, Final, Self, override

from pydantic import BaseModel, ConfigDict, Field, SecretStr
from pydantic_settings import (
    BaseSettings,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
    TomlConfigSettingsSource,
)


CONFIG_FILE_VARIABLE: Final = "CONFIG_FILE"
DEFAULT_CONFIG_FILE: Final = Path(".config/settings.toml")
DEFAULT_DATABASE_SECRET: Final = Path(".secrets/pg_pwd.txt")
DEFAULT_RABBITMQ_SECRET: Final = Path(".secrets/rabbitmq_pwd.txt")

type Port = Annotated[int, Field(ge=1, le=65535)]
type Name = Annotated[str, Field(min_length=1)]

# Pydantic's source hook does not receive the arguments to load().
_CONFIG_PATH: Final[ContextVar[Path | None]] = ContextVar("config_path")


class _Section(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(
        extra="forbid",
        frozen=True,
        hide_input_in_errors=True,
    )


class _PasswordSection(_Section):
    password: SecretStr | None = None
    password_file: Path

    def read_password(self) -> SecretStr:
        """Read the resolved password or its file fallback."""
        if self.password is not None:
            value = self.password.get_secret_value()
        else:
            try:
                value = self.password_file.read_text(encoding="utf-8")
            except (OSError, UnicodeError) as error:
                msg = f"Cannot read {self.password_file}. Create local secrets with `just init`."
                raise ValueError(msg) from error
        value = value.rstrip("\r\n")
        if not value.strip():
            msg = "The configured password is empty."
            raise ValueError(msg)
        return SecretStr(value)


class DatabaseConfig(_PasswordSection):
    """PostgreSQL identity and port published on the development host."""

    username: Name = "kop"
    database: Name = "kop"
    port: Port = 54320
    password_file: Path = DEFAULT_DATABASE_SECRET


class RedisConfig(_Section):
    """Redis port published on the development host."""

    port: Port = 56379


class RabbitMQConfig(_PasswordSection):
    """RabbitMQ identity and ports published on the development host."""

    username: Name = "kop"
    port: Port = 56720
    management_port: Port = 15672
    password_file: Path = DEFAULT_RABBITMQ_SECRET


class Config(BaseSettings):
    """Immutable settings shared by Compose and host-side tooling."""

    model_config: ClassVar[SettingsConfigDict] = SettingsConfigDict(
        frozen=True,
        extra="forbid",
        hide_input_in_errors=True,
        env_prefix="APP__",
        env_nested_delimiter="__",
        nested_model_default_partial_update=True,
    )

    database: DatabaseConfig = Field(default_factory=DatabaseConfig)
    redis: RedisConfig = Field(default_factory=RedisConfig)
    rabbitmq: RabbitMQConfig = Field(default_factory=RabbitMQConfig)

    @classmethod
    def load(cls, *, path: str | Path | None = None) -> Self:
        """Load one TOML file with APP__ environment overrides."""
        token = _CONFIG_PATH.set(_resolve_path(path))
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
        """Precedence is constructor, environment, TOML, then model defaults."""
        try:
            path = _CONFIG_PATH.get()
        except LookupError:
            path = _resolve_path(None)

        sources = (init_settings, env_settings)
        if path is None:
            return sources
        return (*sources, TomlConfigSettingsSource(settings_cls, toml_file=path))


def _resolve_path(path: str | Path | None) -> Path | None:
    requested = path if path is not None else os.environ.get(CONFIG_FILE_VARIABLE)
    if requested is None:
        return DEFAULT_CONFIG_FILE if DEFAULT_CONFIG_FILE.is_file() else None
    resolved = Path(requested)
    if not resolved.is_file():
        msg = f"Configuration file not found at {resolved}"
        raise ValueError(msg)
    return resolved
