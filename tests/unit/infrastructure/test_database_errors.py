# --- UNIT: Database diagnostics and rollback --------------------------------

from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, NonCallableMagicMock, create_autospec
from uuid import uuid4

import pytest
from sqlalchemy import Engine, Insert, Table, create_engine, insert
from sqlalchemy.exc import IntegrityError, ProgrammingError
from sqlalchemy.ext.asyncio import AsyncSession

from kop.application.errors.channel import ChannelAlreadyExistsError
from kop.application.errors.common import (
    AlreadyExistsError,
    ConflictError,
    InternalError,
    NotFoundError,
)
from kop.application.errors.post import SlugAlreadyExistsError
from kop.application.errors.user import UsernameAlreadyExistsError
from kop.domain.enums.user_role import UserRole
from kop.domain.errors.base import AppError
from kop.domain.errors.common import ValidationError
from kop.infrastructure.database.common.errors.handler import (
    DatabaseUnavailableError,
    translate_database_errors,
)
from kop.infrastructure.database.common.errors.policy import POLICY
from kop.infrastructure.database.common.errors.violations import Backend, install
from kop.infrastructure.database.models import BaseORM
from kop.infrastructure.database.transaction_manager import SATransactionManager


class _PostgresError(Exception):
    def __init__(self, sqlstate: str, diagnostic: dict[str, str]) -> None:
        super().__init__("raw database error")
        fields: dict[str, str | None] = {
            "sqlstate": sqlstate,
            "message_primary": None,
            "constraint_name": None,
            "table_name": None,
            "column_name": None,
            "message_detail": None,
        }
        self.diag: SimpleNamespace = SimpleNamespace(**(fields | diagnostic))


# UNIT-91
@pytest.mark.parametrize(
    ("sqlstate", "diagnostic", "expected"),
    [
        (
            "23505",
            {
                "constraint_name": "uq_users_username",
                "message_detail": "Key (username)=(editor) already exists.",
            },
            UsernameAlreadyExistsError(username="editor"),
        ),
        (
            "23505",
            {
                "constraint_name": "uq_posts_slug_live",
                "message_detail": "Key (slug)=(first-post) already exists.",
            },
            SlugAlreadyExistsError(slug="first-post"),
        ),
        (
            "23505",
            {
                "constraint_name": "uq_channels_type",
                "message_detail": "Key (type, destination)=(telegram, @example) already exists.",
            },
            ChannelAlreadyExistsError(type="telegram", destination="@example"),
        ),
        (
            "23505",
            {"constraint_name": "pk_users"},
            AlreadyExistsError(entity="User", fields=("id",)),
        ),
        (
            "23503",
            {
                "constraint_name": "fk_posts_author_id_users_id",
                "message_detail": 'Key (author_id)=(missing) is not present in table "users".',
            },
            NotFoundError(entity="User", value="missing"),
        ),
        (
            "23503",
            {
                "constraint_name": "fk_posts_author_id_users_id",
                "message_primary": (
                    'update or delete on table "users" violates foreign key constraint'
                ),
            },
            ConflictError(entity="User", reason="is still referenced by other records"),
        ),
        (
            "23502",
            {"table_name": "posts", "column_name": "title"},
            ValidationError(subject="title", reason="must not be null"),
        ),
        ("40001", {}, DatabaseUnavailableError()),
        ("42601", {}, None),
    ],
    ids=(
        "duplicate-username",
        "duplicate-slug",
        "duplicate-channel",
        "duplicate-primary-key",
        "missing-parent",
        "referenced-parent",
        "not-null",
        "serialization-failure",
        "unmapped-error",
    ),
)
def test_postgresql_diagnostics_map_to_project_errors(
    sqlstate: str,
    diagnostic: dict[str, str],
    expected: AppError | None,
) -> None:
    driver_error: _PostgresError = _PostgresError(sqlstate, diagnostic)
    error: IntegrityError = IntegrityError(None, None, driver_error, hide_parameters=True)

    translated: BaseException | None = POLICY.translate(
        error, Backend(name="postgresql", driver="psycopg")
    )

    if expected is None:
        assert translated is None
        return

    assert type(translated) is type(expected)
    assert isinstance(translated, AppError)
    assert translated.context == expected.context


# UNIT-92
def test_sqlalchemy_engine_installs_policy() -> None:
    engine: Engine = create_engine("sqlite://")
    install(engine, POLICY)
    users: Table = BaseORM.metadata.tables["users"]
    try:
        with engine.begin() as connection:
            users.create(connection)
            add_user: Insert = insert(users).values(
                username="editor",
                password_hash=b"test",
                role=UserRole.MODERATOR,
                status="active",
                created_at=datetime(2026, 11, 30, tzinfo=UTC),
            )
            connection.execute(add_user.values(id=uuid4()))

            with pytest.raises(UsernameAlreadyExistsError):
                connection.execute(add_user.values(id=uuid4()))
    finally:
        engine.dispose()


# UNIT-93
def test_postgresql_delete_identifies_reference_conflict_without_message_hint() -> None:
    driver_error: _PostgresError = _PostgresError(
        "23503", {"constraint_name": "fk_posts_author_id_users_id"}
    )
    error: IntegrityError = IntegrityError(
        "DELETE FROM users WHERE id = %(id)s", None, driver_error
    )

    translated: BaseException | None = POLICY.translate(
        error, Backend(name="postgresql", driver="psycopg")
    )

    assert isinstance(translated, ConflictError)
    assert translated.entity == "User"
    assert translated.reason == "is still referenced by other records"


# UNIT-94
def test_unmapped_sqlalchemy_error_preserves_cause() -> None:
    error: ProgrammingError = ProgrammingError(
        "select broken", None, RuntimeError("raw database error")
    )
    with pytest.raises(InternalError) as raised, translate_database_errors():
        raise error

    assert raised.value.__cause__ is error
    assert raised.value.context == {}


# UNIT-95
@pytest.mark.parametrize("operation", ["commit", "flush"])
async def test_transaction_rolls_back_on_mapped_error(operation: str) -> None:
    session: NonCallableMagicMock = create_autospec(AsyncSession, instance=True)
    session.in_transaction.return_value = True
    write: AsyncMock = getattr(session, operation)
    failure: UsernameAlreadyExistsError = UsernameAlreadyExistsError(username="editor")
    write.side_effect = failure
    transaction: SATransactionManager = SATransactionManager(session)

    with pytest.raises(UsernameAlreadyExistsError) as raised:
        await getattr(transaction, operation)()

    assert raised.value is failure
    session.rollback.assert_awaited_once()


# UNIT-96
async def test_transaction_preserves_original_error_when_rollback_fails() -> None:
    session: NonCallableMagicMock = create_autospec(AsyncSession, instance=True)
    session.in_transaction.return_value = True
    session.rollback.side_effect = ProgrammingError(None, None, RuntimeError("connection lost"))
    transaction: SATransactionManager = SATransactionManager(session)
    failure: ConflictError = ConflictError(entity="User")

    with pytest.raises(ConflictError) as raised:
        async with transaction.transaction():
            raise failure

    assert raised.value is failure
    assert failure.__notes__ == ["Rollback failed: An internal error occurred"]
