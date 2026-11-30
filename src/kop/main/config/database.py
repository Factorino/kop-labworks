from pathlib import Path
from typing import Annotated

from pydantic import Field, NonNegativeInt, PositiveInt

from kop.main.config.base import BaseConfig, Name, Port
from kop.main.config.secrets import DEFAULT_DATABASE_SECRET, PasswordFileConfig


class PoolConfig(BaseConfig):
    size: PositiveInt = 5
    max_overflow: NonNegativeInt = 10
    timeout: PositiveInt = 30
    recycle: Annotated[int, Field(ge=-1)] = 1800
    pre_ping: bool = True


class DatabaseConfig(PasswordFileConfig):
    host: Name = "127.0.0.1"
    username: Name = "kop"
    database: Name = "kop"
    port: Port = 54320
    password_file: Path = DEFAULT_DATABASE_SECRET
    pool: PoolConfig = Field(default_factory=PoolConfig)
    echo: bool = False
