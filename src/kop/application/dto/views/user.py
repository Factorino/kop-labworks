from datetime import datetime
from typing import Self

from kop.application.dto.base import DTO
from kop.domain.entities.user import User
from kop.domain.enums.permission import Permission
from kop.domain.enums.user_status import UserStatus
from kop.domain.identifiers import UserId


class UserView(DTO):
    id: UserId
    username: str
    role: str
    status: UserStatus
    created_at: datetime

    @classmethod
    def from_domain(cls, user: User) -> Self:
        role: str = "|".join(member.name.lower() for member in user.role if member.name)
        return cls(
            id=user.id,
            username=str(user.username),
            role=role,
            status=user.status,
            created_at=user.created_at,
        )


class CurrentUserView(UserView):
    permissions: tuple[str, ...]

    @classmethod
    def from_user(cls, user: User, permissions: Permission) -> Self:
        user_view: UserView = UserView.from_domain(user)
        user_data = user_view.model_dump()
        permission_names: tuple[str, ...] = tuple(
            member.name.lower() for member in permissions if member.name
        )
        return cls(**user_data, permissions=permission_names)
