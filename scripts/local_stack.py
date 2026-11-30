# --- Local backend stack helper ----------------------------------------------
#
# Initializes local settings and forwards Compose commands.
#
# Related files
#   - .config/settings.toml.example seeds a fresh install.
#   - kop.main.config.Config loads settings for Docker.
#   - docker/docker-compose.local.yml publishes services on loopback.
#
# Recipes
#   `just init`, `just up` and stack lifecycle recipes.

"""Initialize and run the infrastructure used by local development."""

from argparse import ArgumentParser
from base64 import urlsafe_b64encode
from collections.abc import Mapping, Sequence
from contextlib import suppress
import os
from pathlib import Path
from secrets import token_bytes, token_hex
import subprocess
import sys
from tempfile import NamedTemporaryFile
from typing import Final

from dotenv import dotenv_values
import tomli_w

from kop.main.config import (
    DEFAULT_CHANNEL_KEYS,
    DEFAULT_CONFIG_FILE,
    DEFAULT_CSRF_SECRET,
    DEFAULT_DATABASE_SECRET,
    DEFAULT_RABBITMQ_SECRET,
    Config,
)


# --- Command line ------------------------------------------------------------


def main() -> int:
    """Dispatch the commands used by justfile."""
    parser = ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init")
    compose = commands.add_parser("compose")
    compose.add_argument("environment", choices=("local", "development"))
    options, arguments = parser.parse_known_args()

    try:
        if options.command == "init":
            _initialize()
            return 0

        return _compose(Config.load(), options.environment, arguments)
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1


# --- Bootstrap settings ------------------------------------------------------


_LEGACY_ENV_FILE: Final = Path(".config/compose.env")
_LEGACY_PG_SECRET: Final = Path(".config/pg_pwd.txt")
_LEGACY_SETTINGS: Final = {
    "database": {"username": "POSTGRES_USER", "database": "POSTGRES_DB", "port": "POSTGRES_PORT"},
    "redis": {"port": "REDIS_PORT"},
    "rabbitmq": {
        "username": "RABBITMQ_USER",
        "port": "RABBITMQ_PORT",
        "management_port": "RABBITMQ_UI_PORT",
    },
}


def _initialize() -> None:
    paths = (
        DEFAULT_CONFIG_FILE,
        DEFAULT_DATABASE_SECRET,
        DEFAULT_RABBITMQ_SECRET,
        DEFAULT_CSRF_SECRET,
        DEFAULT_CHANNEL_KEYS,
    )
    if all(path.is_file() for path in paths):
        return

    legacy = (
        dotenv_values(_LEGACY_ENV_FILE, interpolate=False) if _LEGACY_ENV_FILE.is_file() else {}
    )
    if not DEFAULT_DATABASE_SECRET.exists():
        password = (
            _LEGACY_PG_SECRET.read_bytes() if _LEGACY_PG_SECRET.is_file() else _new_password()
        )
        _write_if_missing(DEFAULT_DATABASE_SECRET, password)
    if not DEFAULT_RABBITMQ_SECRET.exists():
        rabbitmq_password = legacy.get("RABBITMQ_PASSWORD")
        password = rabbitmq_password.encode() if rabbitmq_password else _new_password()
        _write_if_missing(DEFAULT_RABBITMQ_SECRET, password)
    for path in (DEFAULT_CSRF_SECRET, DEFAULT_CHANNEL_KEYS):
        if not path.exists():
            _write_if_missing(path, urlsafe_b64encode(token_bytes(32)) + b"\n")
    if not DEFAULT_CONFIG_FILE.exists():
        _write_if_missing(DEFAULT_CONFIG_FILE, _initial_settings(legacy))


def _initial_settings(legacy: Mapping[str, str | None]) -> bytes:
    settings: dict[str, dict[str, str | int]] = {}
    for section, fields in _LEGACY_SETTINGS.items():
        overrides = {
            field: int(value) if field.endswith("port") else value
            for field, variable in fields.items()
            if (value := legacy.get(variable))
        }
        if overrides:
            settings[section] = overrides
    if settings:
        return tomli_w.dumps(settings).encode()
    template = DEFAULT_CONFIG_FILE.with_suffix(".toml.example")
    return template.read_bytes()


def _new_password() -> bytes:
    return f"{token_hex(24)}\n".encode()


def _write_if_missing(path: Path, content: bytes) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    # Publish a complete file without replacing one created by another init.
    with NamedTemporaryFile(dir=path.parent, delete_on_close=False) as temporary:
        temporary.write(content)
        temporary.close()
        with suppress(FileExistsError):
            path.hardlink_to(temporary.name)


# --- Compose integration -----------------------------------------------------


def _compose(config: Config, environment: str, arguments: Sequence[str]) -> int:
    database, redis, rabbitmq = config.database, config.redis, config.rabbitmq
    compose_env = {
        **os.environ,
        "KOP_COMPOSE_POSTGRES_USER": database.username,
        "KOP_COMPOSE_POSTGRES_DB": database.database,
        "KOP_COMPOSE_POSTGRES_PORT": str(database.port),
        "KOP_COMPOSE_REDIS_PORT": str(redis.port),
        "KOP_COMPOSE_RABBITMQ_USER": rabbitmq.username,
        "KOP_COMPOSE_RABBITMQ_PORT": str(rabbitmq.port),
        "KOP_COMPOSE_RABBITMQ_UI_PORT": str(rabbitmq.management_port),
    }
    if arguments and arguments[0] == "up":
        compose_env["KOP_COMPOSE_POSTGRES_PASSWORD"] = database.read_password().get_secret_value()
        compose_env["KOP_COMPOSE_RABBITMQ_PASSWORD"] = rabbitmq.read_password().get_secret_value()

    command = ["docker", "compose", "--env-file", os.devnull, "-f", "docker/docker-compose.yml"]
    if environment == "local":
        command.extend(("-f", "docker/docker-compose.local.yml"))
    return subprocess.run([*command, *arguments], env=compose_env, check=False).returncode


# --- Entry point -------------------------------------------------------------


if __name__ == "__main__":
    sys.exit(main())
