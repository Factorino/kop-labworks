from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast
from unittest.mock import AsyncMock, MagicMock, Mock, NonCallableMagicMock, create_autospec
from uuid import UUID

import pytest
from redis.asyncio import Redis
from rich.text import Text
from sqlalchemy.ext.asyncio import AsyncSession
from typer.testing import CliRunner, Result

from kop.domain.enums.user_role import UserRole
from kop.domain.enums.user_status import UserStatus
from kop.domain.identifiers import UserId
from kop.domain.value_objects.password import PasswordHash
from kop.infrastructure.database.models.user import UserORM
from kop.main.cli import container
from kop.main.cli.entrypoint import app
from kop.main.di.providers import auth, database
from kop.presentation.cli.commands.database import IMigrator


if TYPE_CHECKING:
    from sqlalchemy import Update


@pytest.fixture(autouse=True)
def inline_blocking_calls(monkeypatch: pytest.MonkeyPatch) -> None:
    async def inline[**P, T](call: Callable[P, T], *args: P.args, **kwargs: P.kwargs) -> T:
        return call(*args, **kwargs)

    monkeypatch.setattr("asyncio.to_thread", inline)


@pytest.fixture
def settings(tmp_path: Path) -> Path:
    database_password: Path = tmp_path / "database.txt"
    database_password.write_text("test-only\n", encoding="utf-8")
    configuration: Path = tmp_path / "settings.toml"
    configuration.write_text(
        f'[database]\npassword_file = "{database_password.as_posix()}"\n[password]\nrounds = 4\n',
        encoding="utf-8",
    )
    return configuration


@pytest.fixture
def migrator(monkeypatch: pytest.MonkeyPatch) -> NonCallableMagicMock:
    adapter: NonCallableMagicMock = create_autospec(IMigrator, instance=True)
    monkeypatch.setattr(container, "AlembicMigrator", Mock(return_value=adapter))
    return adapter


@pytest.fixture
def session(monkeypatch: pytest.MonkeyPatch) -> NonCallableMagicMock:
    adapter: NonCallableMagicMock = create_autospec(AsyncSession, instance=True)
    adapter.__aenter__.return_value = adapter
    monkeypatch.setattr(database, "AsyncSession", Mock(return_value=adapter))
    return adapter


def test_help_skips_config_and_dependencies(tmp_path: Path) -> None:
    missing: str = str(tmp_path / "missing.toml")
    runner: CliRunner = CliRunner()

    root: Result = runner.invoke(app, ["--config", missing])
    users: Result = runner.invoke(app, ["--config", missing, "users", "set-password", "--help"])
    invalid: Result = runner.invoke(app, ["--config", missing, "db", "current"])

    assert root.exit_code == users.exit_code == 0
    assert "Database schema migrations" in Text.from_ansi(root.stdout).plain
    help_text: str = Text.from_ansi(users.stdout).plain
    for option in ("--username", "--password", "--unblock"):
        assert option in help_text
    assert invalid.exit_code == 2
    assert "Configuration file not found" in invalid.stderr


@pytest.mark.parametrize(
    ("args", "method", "expected_args", "expected_keywords", "stdout"),
    [
        (["upgrade"], "upgrade", ("head",), {}, ""),
        (["upgrade", "one"], "upgrade", ("one",), {}, ""),
        (["downgrade", "--", "-1"], "downgrade", ("-1",), {}, ""),
        (["revision", "-m", "migration"], "revision", ("migration",), {"autogenerate": True}, ""),
        (
            ["revision", "--message", "migration", "--empty"],
            "revision",
            ("migration",),
            {"autogenerate": False},
            "",
        ),
        (["current"], "current", (), {}, "base\n"),
    ],
)
def test_database_commands_dispatch_draft_arguments(
    settings: Path,
    migrator: NonCallableMagicMock,
    *,
    args: list[str],
    method: str,
    expected_args: tuple[str, ...],
    expected_keywords: dict[str, bool],
    stdout: str,
) -> None:
    migrator.current.return_value = None
    result: Result = CliRunner().invoke(app, ["--config", str(settings), "db", *args])

    assert result.exit_code == 0
    assert result.stdout == stdout
    getattr(migrator, method).assert_called_once_with(*expected_args, **expected_keywords)


def test_create_admin_prompts_without_echoing_the_password(
    settings: Path,
    session: NonCallableMagicMock,
) -> None:
    session.scalar.return_value = False
    password: str = "Initial-Pass-2026"

    result: Result = CliRunner().invoke(
        app,
        ["--config", str(settings), "users", "create-admin"],
        input=f"Operator\n{password}\n{password}\n",
    )

    assert result.exit_code == 0
    assert password not in result.output
    account: UserORM = session.add.call_args.args[0]
    assert f"created administrator operator ({account.id})" in result.stdout
    assert account.id.version == 7
    assert account.role is UserRole.ADMIN
    session.commit.assert_awaited_once()
    session.__aexit__.assert_awaited_once()


def test_application_error_reaches_stderr(settings: Path, session: NonCallableMagicMock) -> None:
    session.scalar.return_value = True

    result: Result = CliRunner().invoke(
        app,
        [
            "--config",
            str(settings),
            "users",
            "create-admin",
            "--username",
            "operator",
            "--password",
            "Initial-Pass-2026",
        ],
    )

    assert result.exit_code == 1
    assert result.stdout == ""
    assert "username=operator already exists" in result.stderr
    session.add.assert_not_called()
    session.__aexit__.assert_awaited_once()


def test_set_password_reuses_the_stored_role_and_unblocks(
    settings: Path,
    session: NonCallableMagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    account_id: UserId = UserId(UUID(int=1))
    account: UserORM = UserORM(
        id=account_id,
        username="operator",
        password_hash=PasswordHash(b"old"),
        role=UserRole.MODERATOR,
        status=UserStatus.BLOCKED,
        created_at=datetime(2026, 11, 30, tzinfo=UTC),
    )
    session.scalar.side_effect = [account, account_id]
    redis: MagicMock = MagicMock(spec=Redis)
    redis.__aenter__.return_value = redis
    redis.smembers = AsyncMock(return_value=set())
    monkeypatch.setattr(auth, "Redis", Mock(return_value=redis))

    result: Result = CliRunner().invoke(
        app,
        [
            "--config",
            str(settings),
            "users",
            "set-password",
            "--username",
            "operator",
            "--password",
            "Recovery-Pass-2026",
            "--unblock",
        ],
    )

    assert result.exit_code == 0
    assert result.stdout.strip() == "password set for operator; its sessions were ended"
    statement: Update = session.scalar.await_args.args[0]
    parameters: dict[str, Any] | None = statement.compile().params
    assert parameters is not None
    assert parameters["role"] is UserRole.MODERATOR
    assert parameters["status"] is UserStatus.ACTIVE
    assert parameters["password_hash"] != b"old"
    cast("AsyncMock", redis.smembers).assert_awaited_once_with(
        f"kop:auth:user-sessions:{account_id}"
    )
    session.commit.assert_awaited_once()
