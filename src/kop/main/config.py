"""Resolve backend settings for local tooling and the application."""

from contextvars import ContextVar
from datetime import timedelta
import os
from pathlib import Path
from typing import Annotated, ClassVar, Final, Self, override

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    PositiveFloat,
    PositiveInt,
    SecretStr,
    model_validator,
)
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
DEFAULT_CSRF_SECRET: Final = Path(".secrets/csrf_key.txt")
DEFAULT_CHANNEL_KEYS: Final = Path(".secrets/channel_keys.txt")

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
    """PostgreSQL connection settings."""

    host: Name = "127.0.0.1"
    username: Name = "kop"
    database: Name = "kop"
    port: Port = 54320
    password_file: Path = DEFAULT_DATABASE_SECRET


class RedisConfig(_Section):
    """Redis connection settings for account sessions."""

    host: Name = "127.0.0.1"
    port: Port = 56379
    db: Annotated[int, Field(ge=0)] = 0
    password: SecretStr | None = None
    password_file: Path | None = None

    def read_password(self) -> str | None:
        """Resolve optional authentication for the Redis session store."""
        return _read_optional_secret(self.password, self.password_file)


class PasswordConfig(_Section):
    """Bcrypt settings shared with account authentication."""

    rounds: Annotated[int, Field(ge=4, le=31)] = 12
    pepper: SecretStr | None = None
    pepper_file: Path | None = None

    def read_pepper(self) -> bytes:
        """Return the configured pepper or the legacy unpeppered default."""
        return (_read_optional_secret(self.pepper, self.pepper_file) or "").encode()


class RabbitMQConfig(_PasswordSection):
    """RabbitMQ identity and ports published on the development host."""

    host: Name = "127.0.0.1"
    username: Name = "kop"
    port: Port = 56720
    management_port: Port = 15672
    password_file: Path = DEFAULT_RABBITMQ_SECRET
    virtual_host: str = "/"
    prefetch: PositiveInt = 10
    delivery_limit: PositiveInt = 5


class ServerConfig(_Section):
    host: Name = "127.0.0.1"
    port: Port = 8000


class APIConfig(_Section):
    docs_enabled: bool = True
    trace_header: Name = "X-Trace-Id"
    require_trace_id: bool = False
    readiness_timeout_seconds: PositiveFloat = 1.0


class SessionConfig(_Section):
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
        value = _read_optional_secret(self.csrf_secret, self.csrf_secret_file)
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


class MediaConfig(_Section):
    root: Path = Path("var/media")
    max_upload_bytes: PositiveInt = 10 * 1024 * 1024
    max_image_pixels: PositiveInt = 50_000_000


class TelegramConfig(_Section):
    api_base_url: str = "https://api.telegram.org"
    timeout_seconds: PositiveFloat = 30


class VkConfig(_Section):
    api_base_url: str = "https://api.vk.com/method"
    api_version: str = "5.199"
    timeout_seconds: PositiveFloat = 30
    requests_per_second: PositiveFloat = 3


class ChannelsConfig(_Section):
    telegram: TelegramConfig = Field(default_factory=TelegramConfig)
    vk: VkConfig = Field(default_factory=VkConfig)


class SecurityConfig(_Section):
    credentials_keys: tuple[SecretStr, ...] = ()
    credentials_keys_file: Path = DEFAULT_CHANNEL_KEYS

    def read_credentials_keys(self) -> tuple[str, ...]:
        if self.credentials_keys:
            return tuple(key.get_secret_value() for key in self.credentials_keys)
        value = _read_optional_secret(None, self.credentials_keys_file)
        return tuple(line.strip() for line in (value or "").splitlines() if line.strip())


class DeliveryConfig(_Section):
    max_attempts: PositiveInt = 6
    base_delay_seconds: PositiveFloat = 10
    max_delay_seconds: PositiveFloat = 600
    lease_seconds: PositiveInt = 300
    relay_batch_size: Annotated[PositiveInt, Field(le=1000)] = 100
    relay_poll_seconds: PositiveFloat = 2
    reaper_interval_seconds: PositiveInt = 30
    heartbeat_dir: Path = Path("var/heartbeat")

    @property
    def lease(self) -> timedelta:
        return timedelta(seconds=self.lease_seconds)

    @model_validator(mode="after")
    def _validate_delays(self) -> Self:
        if self.base_delay_seconds > self.max_delay_seconds:
            raise ValueError("Delivery base delay must not exceed the maximum delay")
        return self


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


def _read_optional_secret(value: SecretStr | None, path: Path | None) -> str | None:
    if value is not None:
        return value.get_secret_value()
    if path is None:
        return None
    try:
        return path.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeError) as error:
        raise ValueError(f"Cannot read {path}") from error
