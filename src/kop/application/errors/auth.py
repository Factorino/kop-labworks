from typing import ClassVar

from kop.application.errors.base import ApplicationError
from kop.application.errors.status_code import StatusCode
from kop.domain.errors.base import error


@error
class AuthenticationError(ApplicationError):
    code: ClassVar[str] = StatusCode.AUTHENTICATION_ERROR
    msg: str = "Authentication failed"


@error
class MissingCredentialsError(AuthenticationError):
    code: ClassVar[str] = StatusCode.MISSING_CREDENTIALS_ERROR
    msg: str = "Authentication required"


# Same message for an unknown username and a wrong password, so usernames
# cannot be enumerated.
@error
class InvalidCredentialsError(AuthenticationError):
    code: ClassVar[str] = StatusCode.INVALID_CREDENTIALS_ERROR
    msg: str = "Invalid username or password"


@error
class InvalidSessionError(AuthenticationError):
    code: ClassVar[str] = StatusCode.INVALID_SESSION_ERROR
    msg: str = "Session is invalid or has been revoked"


@error
class SessionExpiredError(AuthenticationError):
    code: ClassVar[str] = StatusCode.SESSION_EXPIRED_ERROR
    msg: str = "Session has expired"


@error
class AccountDisabledError(AuthenticationError):
    code: ClassVar[str] = StatusCode.ACCOUNT_DISABLED_ERROR
    msg: str = "Account is disabled"


@error
class AccessDeniedError(ApplicationError):
    code: ClassVar[str] = StatusCode.ACCESS_DENIED_ERROR
    msg: str = "Access denied"


@error
class SelfModificationError(AccessDeniedError):
    code: ClassVar[str] = StatusCode.SELF_MODIFICATION_ERROR
    msg: str = "You cannot change the role or the status of your own account"


@error
class WrongCurrentPasswordError(AccessDeniedError):
    code: ClassVar[str] = StatusCode.WRONG_CURRENT_PASSWORD_ERROR
    msg: str = "Current password is incorrect"
