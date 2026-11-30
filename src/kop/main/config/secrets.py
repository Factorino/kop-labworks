from pathlib import Path
from typing import Final

from pydantic import SecretStr

from kop.main.config.base import BaseConfig


DEFAULT_DATABASE_SECRET: Final[Path] = Path(".secrets/pg_pwd.txt")
DEFAULT_RABBITMQ_SECRET: Final[Path] = Path(".secrets/rabbitmq_pwd.txt")
DEFAULT_CSRF_SECRET: Final[Path] = Path(".secrets/csrf_key.txt")
DEFAULT_CHANNEL_KEYS: Final[Path] = Path(".secrets/channel_keys.txt")


class PasswordFileConfig(BaseConfig):
    password: SecretStr | None = None
    password_file: Path

    def read_password(self) -> SecretStr:
        if self.password is not None:
            value: str = self.password.get_secret_value()
        else:
            try:
                value = self.password_file.read_text(encoding="utf-8")
            except (OSError, UnicodeError) as error:
                raise ValueError(
                    f"Cannot read {self.password_file}. Create local secrets with `just init`."
                ) from error

        value = value.rstrip("\r\n")
        if not value.strip():
            raise ValueError("The configured password is empty.")

        return SecretStr(value)


def read_optional_secret(value: SecretStr | None, path: Path | None) -> str | None:
    if value is not None:
        return value.get_secret_value()
    if path is None:
        return None
    try:
        return path.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeError) as error:
        raise ValueError(f"Cannot read {path}") from error
