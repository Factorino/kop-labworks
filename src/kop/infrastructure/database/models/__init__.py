from kop.infrastructure.database.models.base import BaseORM
from kop.infrastructure.database.models.channel import ChannelORM
from kop.infrastructure.database.models.media_asset import MediaAssetORM
from kop.infrastructure.database.models.outbox import OutboxORM
from kop.infrastructure.database.models.post import PostORM
from kop.infrastructure.database.models.post_target import PostTargetORM
from kop.infrastructure.database.models.user import UserORM


# Importing every model registers its table; autogenerate sees only those.
__all__: list[str] = [
    "BaseORM",
    "ChannelORM",
    "MediaAssetORM",
    "OutboxORM",
    "PostORM",
    "PostTargetORM",
    "UserORM",
]
