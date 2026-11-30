from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class UploadPolicy:
    """How much of an uploaded file the transport reads.

    One byte past the limit is read on purpose: that is how the use case
    behind it tells "exactly at the limit" from "larger", without the route
    ever holding more than the limit in memory.
    """

    max_bytes: int

    @property
    def read_size(self) -> int:
        return self.max_bytes + 1
