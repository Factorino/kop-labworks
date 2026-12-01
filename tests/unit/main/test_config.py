# --- UNIT: Backend settings and source precedence ---------------------------

from __future__ import annotations

from typing import TYPE_CHECKING

from pydantic import ValidationError
import pytest

from kop.main.config import Config, Environment, PoolConfig, ServerConfig, ServiceConfig
from kop.main.config.auth import SessionConfig


if TYPE_CHECKING:
    from pathlib import Path


# UNIT-109
def test_config_file_selection_and_setting_precedence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("CONFIG_FILE", raising=False)
    monkeypatch.delenv("APP__SERVER__PORT", raising=False)
    default: Path = tmp_path / ".config" / "settings.toml"
    default.parent.mkdir()
    default.write_text("[server]\nport = 8100\n", encoding="utf-8")
    selected: Path = tmp_path / "selected.toml"
    selected.write_text('[server]\nhost = "192.0.2.1"\nport = 8200\n', encoding="utf-8")

    assert Config.load().server.port == 8100

    monkeypatch.setenv("CONFIG_FILE", str(selected))
    monkeypatch.setenv("APP__SERVER__PORT", "8300")

    assert Config.load().server == ServerConfig(host="192.0.2.1", port=8300)
    assert Config.load(path=default).server == ServerConfig(port=8300)
    assert Config(server=ServerConfig(port=8400)).server.port == 8400

    with pytest.raises(ValueError, match="Configuration file not found"):
        Config.load(path=tmp_path / "missing.toml")

    assert Config.load().server.host == "192.0.2.1"


# UNIT-110
def test_pool_settings_merge_toml_and_nested_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings: Path = tmp_path / "pool.toml"
    settings.write_text(
        "[database.pool]\nsize = 3\nmax_overflow = 2\nrecycle = -1\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("APP__DATABASE__POOL__MAX_OVERFLOW", "0")

    assert Config.load(path=settings).database.pool == PoolConfig(
        size=3, max_overflow=0, recycle=-1
    )


# UNIT-111
@pytest.mark.parametrize(
    ("field", "value"),
    [("size", 0), ("max_overflow", -1), ("timeout", 0), ("recycle", -2)],
    ids=(
        "zero-size",
        "negative-overflow",
        "zero-timeout",
        "invalid-recycle",
    ),
)
def test_pool_rejects_invalid_limits(field: str, value: int) -> None:
    with pytest.raises(ValidationError, match=field):
        PoolConfig.model_validate({field: value})


# UNIT-112
def test_server_rejects_reload_with_multiple_workers() -> None:
    with pytest.raises(ValidationError, match="reload cannot be combined with multiple workers"):
        ServerConfig(workers=2, reload=True)


# UNIT-113
def test_service_fields_load_from_toml_and_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings: Path = tmp_path / "service.toml"
    settings.write_text(
        '[service]\nname = "blog-preview"\ntitle = "Preview"\nversion = "1.2.3"\ndebug = true\n',
        encoding="utf-8",
    )
    monkeypatch.setenv("APP__SERVICE__ENVIRONMENT", "TESTING")

    assert Config.load(path=settings).service == ServiceConfig(
        name="blog-preview",
        title="Preview",
        version="1.2.3",
        environment=Environment.TESTING,
        debug=True,
    )


# UNIT-114
def test_production_settings_reject_debug_reload_and_insecure_cookies() -> None:
    with pytest.raises(ValidationError, match=r"service\.debug must be off in production"):
        ServiceConfig(environment=Environment.PRODUCTION, debug=True)

    production: ServiceConfig = ServiceConfig(environment=Environment.PRODUCTION)
    with pytest.raises(ValidationError, match=r"server\.reload must be off in production"):
        Config(service=production, server=ServerConfig(reload=True))
    with pytest.raises(ValidationError, match=r"session\.cookie_secure must be on in production"):
        Config(service=production, session=SessionConfig(cookie_secure=False))
