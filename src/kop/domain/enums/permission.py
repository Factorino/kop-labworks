from enum import Flag, auto


class Permission(Flag):
    NONE = 0
    VIEW_DRAFTS = auto()
    MANAGE_POSTS = auto()
    DELETE_POSTS = auto()
    MANAGE_MEDIA = auto()
    MANAGE_CHANNELS = auto()
    MANAGE_STAFF = auto()

    EDIT_CONTENT = VIEW_DRAFTS | MANAGE_POSTS | MANAGE_MEDIA
    ALL = EDIT_CONTENT | DELETE_POSTS | MANAGE_CHANNELS | MANAGE_STAFF
