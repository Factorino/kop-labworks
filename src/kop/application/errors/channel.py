from typing import ClassVar

from kop.application.errors.base import ApplicationError
from kop.application.errors.common import AlreadyExistsError, ConflictError, NotFoundError
from kop.application.errors.status_code import StatusCode
from kop.domain.errors.base import error


@error
class ChannelNotFoundError(NotFoundError):
    entity: str = "Channel"


@error
class PostTargetNotFoundError(NotFoundError):
    entity: str = "Delivery"


@error
class ChannelAlreadyExistsError(AlreadyExistsError):
    msg: str = "{entity} of type {type} for {destination} already exists"

    entity: str = "Channel"
    type: str
    destination: str


@error
class UnsupportedChannelTypeError(ApplicationError):
    code: ClassVar[str] = StatusCode.UNSUPPORTED_CHANNEL_TYPE_ERROR
    msg: str = "Channel type '{type}' is not supported; known types: {known}"

    type: str
    known: str


@error
class ChannelInactiveError(ConflictError):
    code: ClassVar[str] = StatusCode.CHANNEL_INACTIVE_ERROR
    msg: str = "{entity} {title} is disabled"

    entity: str = "Channel"
    reason: str = "is disabled"
    title: str


# Classified by what delivery should do next, not by which API raised them.


@error
class ChannelError(ApplicationError):
    code: ClassVar[str] = StatusCode.CHANNEL_ERROR
    msg: str = "The channel rejected the request: {detail}"

    detail: str


@error
class ChannelTransientError(ChannelError):
    code: ClassVar[str] = StatusCode.CHANNEL_TRANSIENT_ERROR
    msg: str = "The channel is temporarily unavailable: {detail}"


# Retried after the channel's delay without spending an attempt.
@error
class ChannelRateLimitedError(ChannelError):
    code: ClassVar[str] = StatusCode.CHANNEL_RATE_LIMITED_ERROR
    msg: str = "The channel asked to retry after {retry_after_seconds} s: {detail}"

    retry_after_seconds: int


@error
class ChannelPermanentError(ChannelError):
    code: ClassVar[str] = StatusCode.CHANNEL_PERMANENT_ERROR
    msg: str = "The channel refused the request: {detail}"


@error
class ChannelAuthError(ChannelPermanentError):
    code: ClassVar[str] = StatusCode.CHANNEL_AUTH_ERROR
    msg: str = "The channel refused the credentials: {detail}"
