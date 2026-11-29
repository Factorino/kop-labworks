from enum import Flag, auto


class UserRole(Flag):
    MODERATOR = auto()
    ADMIN = auto()

    STAFF = MODERATOR | ADMIN
