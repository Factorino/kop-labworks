from pathlib import Path

from pydantic import PositiveInt

from kop.main.config.base import Name, Port
from kop.main.config.secrets import DEFAULT_RABBITMQ_SECRET, PasswordFileConfig


class RabbitMQConfig(PasswordFileConfig):
    host: Name = "127.0.0.1"
    username: Name = "kop"
    port: Port = 56720
    management_port: Port = 15672
    password_file: Path = DEFAULT_RABBITMQ_SECRET
    virtual_host: str = "/"
    prefetch: PositiveInt = 10
    delivery_limit: PositiveInt = 5
