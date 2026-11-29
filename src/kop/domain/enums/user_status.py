from enum import StrEnum, auto


class UserStatus(StrEnum):
    ACTIVE = auto()
    BLOCKED = auto()
