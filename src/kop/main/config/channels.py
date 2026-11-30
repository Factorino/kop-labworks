from pydantic import Field, PositiveFloat

from kop.main.config.base import BaseConfig


class TelegramConfig(BaseConfig):
    api_base_url: str = "https://api.telegram.org"
    timeout_seconds: PositiveFloat = 30


class VkConfig(BaseConfig):
    api_base_url: str = "https://api.vk.com/method"
    api_version: str = "5.199"
    timeout_seconds: PositiveFloat = 30
    requests_per_second: PositiveFloat = 3


class ChannelsConfig(BaseConfig):
    telegram: TelegramConfig = Field(default_factory=TelegramConfig)
    vk: VkConfig = Field(default_factory=VkConfig)
