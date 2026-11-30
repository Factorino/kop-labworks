from typing import Self

from pydantic import PositiveInt, model_validator

from kop.main.config.base import BaseConfig, Name, Port


class ServerConfig(BaseConfig):
    host: Name = "127.0.0.1"
    port: Port = 8000
    workers: PositiveInt | None = None
    reload: bool = False

    @model_validator(mode="after")
    def _validate_worker_mode(self) -> Self:
        if self.reload and self.workers is not None and self.workers > 1:
            raise ValueError("server.reload cannot be combined with multiple workers")
        return self
