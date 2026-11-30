from enum import StrEnum
from pathlib import Path

from pydantic import field_validator

from kop.main.config.base import BaseConfig


class LogLevel(StrEnum):
    DEBUG = "DEBUG"
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"


class LoggingConfig(BaseConfig):
    level: LogLevel = LogLevel.INFO
    json_format: bool = True
    file_path: Path | None = None

    @field_validator("level", mode="before")
    @classmethod
    def _normalize_level(cls, value: object) -> object:
        return value.upper() if isinstance(value, str) else value
