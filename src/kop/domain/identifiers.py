from typing import NewType
from uuid import UUID


ChannelId = NewType("ChannelId", UUID)
MediaId = NewType("MediaId", UUID)
PostId = NewType("PostId", UUID)
PostTargetId = NewType("PostTargetId", UUID)
UserId = NewType("UserId", UUID)
