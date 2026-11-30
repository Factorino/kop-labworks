from pathlib import Path

from pydantic import SecretStr

from kop.main.config.base import BaseConfig
from kop.main.config.secrets import DEFAULT_CHANNEL_KEYS, read_optional_secret


class SecurityConfig(BaseConfig):
    credentials_keys: tuple[SecretStr, ...] = ()
    credentials_keys_file: Path = DEFAULT_CHANNEL_KEYS

    def read_credentials_keys(self) -> tuple[str, ...]:
        if self.credentials_keys:
            return tuple(key.get_secret_value() for key in self.credentials_keys)
        value: str | None = read_optional_secret(None, self.credentials_keys_file)
        return tuple(line.strip() for line in (value or "").splitlines() if line.strip())
