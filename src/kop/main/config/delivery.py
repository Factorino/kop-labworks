from datetime import timedelta
from pathlib import Path
from typing import Annotated, Self

from pydantic import Field, PositiveFloat, PositiveInt, model_validator

from kop.main.config.base import BaseConfig


class DeliveryConfig(BaseConfig):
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
