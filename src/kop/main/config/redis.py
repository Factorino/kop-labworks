from pathlib import Path
from typing import Annotated

from pydantic import Field, SecretStr

from kop.main.config.base import BaseConfig, Name, Port
from kop.main.config.secrets import read_optional_secret


class RedisConfig(BaseConfig):
    host: Name = "127.0.0.1"
    port: Port = 56379
    db: Annotated[int, Field(ge=0)] = 0
    password: SecretStr | None = None
    password_file: Path | None = None

    def read_password(self) -> str | None:
        return read_optional_secret(self.password, self.password_file)
