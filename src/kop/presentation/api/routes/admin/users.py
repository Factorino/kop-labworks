from typing import Literal

from dishka.integrations.fastapi import DishkaRoute, FromDishka
from fastapi import APIRouter, Depends, status

from kop.application.commands.users.create_user import (
    CreateUser,
    CreateUserRequest,
    CreateUserResponse,
)
from kop.application.commands.users.delete_user import DeleteUser, DeleteUserRequest
from kop.application.commands.users.reset_password import (
    ResetPassword,
    ResetPasswordBody,
    ResetPasswordRequest,
)
from kop.application.commands.users.revoke_user_sessions import (
    RevokeUserSessions,
    RevokeUserSessionsRequest,
)
from kop.application.commands.users.update_user import (
    UpdateUser,
    UpdateUserRequest,
    UpdateUserResponse,
)
from kop.application.common.sentinel import NOTSET, MaybeSet
from kop.application.dto.base import DTO
from kop.application.queries.users.get_user import GetUser, GetUserRequest, GetUserResponse
from kop.application.queries.users.list_users import (
    ListUsers,
    ListUsersRequest,
    ListUsersResponse,
)
from kop.domain.enums.user_role import UserRole
from kop.domain.enums.user_status import UserStatus
from kop.domain.identifiers import UserId
from kop.presentation.api.dependencies.security import SessionAuth, require_csrf


router = APIRouter(
    prefix="/admin/users",
    tags=["Admin: users"],
    route_class=DishkaRoute,
    dependencies=[Depends(require_csrf)],
)


type RoleName = Literal["admin", "moderator"]


class CreateUserBody(DTO):
    username: str
    password: str
    role: RoleName = "moderator"


class UpdateUserBody(DTO):
    role: MaybeSet[RoleName] = NOTSET
    status: MaybeSet[UserStatus] = NOTSET


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_user(
    body: CreateUserBody,
    interactor: FromDishka[CreateUser],
    _session: SessionAuth,
) -> CreateUserResponse:
    request = CreateUserRequest(
        username=body.username,
        password=body.password,
        role=UserRole[body.role.upper()],
    )
    return await interactor.execute(request)


@router.post("/search")
async def search_users(
    request: ListUsersRequest,
    interactor: FromDishka[ListUsers],
    _session: SessionAuth,
) -> ListUsersResponse:
    return await interactor.execute(request)


@router.get("/{user_id}")
async def get_user(
    user_id: UserId,
    interactor: FromDishka[GetUser],
    _session: SessionAuth,
) -> GetUserResponse:
    return await interactor.execute(GetUserRequest(user_id=user_id))


@router.patch("/{user_id}")
async def update_user(
    user_id: UserId,
    body: UpdateUserBody,
    interactor: FromDishka[UpdateUser],
    _session: SessionAuth,
) -> UpdateUserResponse:
    role_name = body.role
    role = UserRole[role_name.upper()] if isinstance(role_name, str) else NOTSET
    request = UpdateUserRequest(user_id=user_id, role=role, status=body.status)
    return await interactor.execute(request)


@router.put("/{user_id}/password", status_code=status.HTTP_204_NO_CONTENT)
async def reset_password(
    user_id: UserId,
    body: ResetPasswordBody,
    interactor: FromDishka[ResetPassword],
    _session: SessionAuth,
) -> None:
    await interactor.execute(ResetPasswordRequest(user_id=user_id, **body.model_dump()))


@router.delete("/{user_id}/sessions", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_user_sessions(
    user_id: UserId,
    interactor: FromDishka[RevokeUserSessions],
    _session: SessionAuth,
) -> None:
    await interactor.execute(RevokeUserSessionsRequest(user_id=user_id))


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_user(
    user_id: UserId,
    interactor: FromDishka[DeleteUser],
    _session: SessionAuth,
) -> None:
    await interactor.execute(DeleteUserRequest(user_id=user_id))
