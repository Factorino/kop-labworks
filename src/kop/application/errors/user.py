from kop.application.errors.common import AlreadyExistsError, NotFoundError
from kop.domain.errors.base import error


@error
class UserNotFoundError(NotFoundError):
    entity: str = "User"


@error
class UsernameAlreadyExistsError(AlreadyExistsError):
    msg: str = "{entity} with username={username} already exists"

    entity: str = "User"
    username: str
