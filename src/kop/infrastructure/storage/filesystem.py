import asyncio
from collections.abc import AsyncIterator
import os
from pathlib import Path
import tempfile
from typing import IO, Final, override

from kop.application.errors.media import MediaNotFoundError
from kop.application.interfaces.storage.media_storage import IMediaStorage


_CHUNK_SIZE: Final[int] = 64 * 1024


class FileSystemMediaStorage(IMediaStorage):
    def __init__(self, root: Path) -> None:
        self._root: Path = root.resolve()

    @override
    async def save(self, key: str, data: bytes) -> None:
        await asyncio.to_thread(self._write, self._path(key), data)

    @override
    async def open(self, key: str) -> AsyncIterator[bytes]:
        path: Path = self._path(key)
        try:
            handle: IO[bytes] = await asyncio.to_thread(path.open, "rb")
        except FileNotFoundError as error:
            raise MediaNotFoundError(field="storage_key", value=key) from error
        return self._chunks(handle)

    @override
    async def delete(self, key: str) -> None:
        await asyncio.to_thread(self._path(key).unlink, missing_ok=True)

    def _path(self, key: str) -> Path:
        path: Path = (self._root / key).resolve()
        if not path.is_relative_to(self._root):
            raise ValueError(f"storage key {key!r} escapes the media root")
        return path

    @staticmethod
    async def _chunks(handle: IO[bytes]) -> AsyncIterator[bytes]:
        try:
            while chunk := await asyncio.to_thread(handle.read, _CHUNK_SIZE):
                yield chunk
        finally:
            await asyncio.to_thread(handle.close)

    @staticmethod
    def _write(path: Path, data: bytes) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temporary:
            temporary.write(data)
            temporary.flush()
            os.fsync(temporary.fileno())
        Path(temporary.name).replace(path)
