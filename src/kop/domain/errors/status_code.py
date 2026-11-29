from enum import StrEnum, auto


class StatusCode(StrEnum):
    APP_ERROR = auto()

    DOMAIN_ERROR = auto()
    VALIDATION_ERROR = auto()

    USER_STATUS_TRANSITION_ERROR = auto()

    POST_STATE_ERROR = auto()
    POST_DELETED_ERROR = auto()
    EMPTY_POST_ERROR = auto()

    DELIVERY_STATE_ERROR = auto()
