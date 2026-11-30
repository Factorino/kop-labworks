from enum import StrEnum
from importlib.metadata import PackageNotFoundError, version
from typing import Self

from pydantic import Field, field_validator, model_validator

from kop.main.config.base import BaseConfig, Name


class Environment(StrEnum):
    LOCAL = "local"
    DEVELOPMENT = "development"
    TESTING = "testing"
    STAGING = "staging"
    PRODUCTION = "production"


def _installed_version() -> str:
    try:
        return version("kop")
    except PackageNotFoundError:
        return "0.0.0"


class ServiceConfig(BaseConfig):
    name: Name = "kop-labworks"
    title: Name = "Personal blog aggregator"
    version: Name = Field(default_factory=_installed_version)
    environment: Environment = Environment.LOCAL
    debug: bool = False

    @field_validator("environment", mode="before")
    @classmethod
    def _normalize_environment(cls, value: object) -> object:
        return value.lower() if isinstance(value, str) else value

    @model_validator(mode="after")
    def _validate_debug(self) -> Self:
        if self.environment is Environment.PRODUCTION and self.debug:
            raise ValueError("service.debug must be off in production")
        return self
