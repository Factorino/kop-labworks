from datetime import UTC, datetime
from typing import override
from unittest.mock import NonCallableMagicMock, create_autospec
from uuid import UUID

import pytest

from kop.application.interfaces.auth.identity_provider import IIdentityProvider
from kop.application.interfaces.common.clock import IClock
from kop.application.interfaces.common.transaction_manager import AbstractTransactionManager
from kop.application.services.access import AccessService
from kop.domain.entities.user import User
from kop.domain.enums.user_role import UserRole
from kop.domain.identifiers import UserId
from kop.domain.services.permission import PermissionService
from kop.domain.value_objects.password import PasswordHash
from kop.domain.value_objects.username import Username


@pytest.fixture
def now() -> datetime:
    return datetime(2026, 1, 1, tzinfo=UTC)


@pytest.fixture
def administrator(now: datetime) -> User:
    return User(
        id=UserId(UUID(int=10)),
        username=Username(value="administrator"),
        password_hash=PasswordHash(b"admin-hash"),
        role=UserRole.ADMIN,
        created_at=now,
    )


@pytest.fixture
def access() -> AccessService:
    return AccessService(PermissionService())


@pytest.fixture
def identity(administrator: User) -> NonCallableMagicMock:
    provider: NonCallableMagicMock = create_autospec(IIdentityProvider, instance=True)
    provider.get_current_user.return_value = administrator
    return provider


@pytest.fixture
def clock(now: datetime) -> NonCallableMagicMock:
    port: NonCallableMagicMock = create_autospec(IClock, instance=True)
    port.now.return_value = now
    return port


@pytest.fixture
def transaction_manager() -> AbstractTransactionManager:
    return _TransactionManager()


class _TransactionManager(AbstractTransactionManager):
    @override
    async def commit(self) -> None:
        pass

    @override
    async def flush(self) -> None:
        pass

    @override
    async def rollback(self) -> None:
        pass
