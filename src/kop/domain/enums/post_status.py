from enum import StrEnum, auto


class PostStatus(StrEnum):
    DRAFT = auto()
    PUBLISHED = auto()
    UNPUBLISHED = auto()
