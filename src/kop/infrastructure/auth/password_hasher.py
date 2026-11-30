import asyncio
from base64 import b64encode
import hmac
from typing import ClassVar, Literal, override

import bcrypt

from kop.application.interfaces.auth.password_hasher import IPasswordHasher
from kop.domain.value_objects.password import PasswordHash, PlainPassword


class BcryptPasswordHasher(IPasswordHasher):
    _DIGEST: ClassVar[str] = "sha256"

    _DUMMY_SECRET: ClassVar[bytes] = b"kop-timing-equaliser"

    def __init__(self, pepper: bytes, rounds: int) -> None:
        self._pepper: bytes = pepper
        self._rounds: int = rounds
        self._dummy_hash: bytes | None = None

    @override
    async def hash(self, password: PlainPassword) -> PasswordHash:
        peppered: bytes = self._peppered(password.value)
        hashed: bytes = await asyncio.to_thread(
            bcrypt.hashpw,
            peppered,
            bcrypt.gensalt(rounds=self._rounds),
        )
        return PasswordHash(hashed)

    @override
    async def verify(self, plain: PlainPassword, hashed: PasswordHash) -> bool:
        return await asyncio.to_thread(self._check, self._peppered(plain.value), hashed)

    @override
    async def verify_nothing(self, plain: str) -> Literal[False]:
        if self._dummy_hash is None:
            self._dummy_hash = await asyncio.to_thread(
                bcrypt.hashpw,
                self._DUMMY_SECRET,
                bcrypt.gensalt(rounds=self._rounds),
            )
        await asyncio.to_thread(self._check, self._peppered(plain), self._dummy_hash)
        return False

    def _peppered(self, password: str) -> bytes:
        digest: bytes = hmac.new(self._pepper, password.encode(), self._DIGEST).digest()
        return b64encode(digest)

    @staticmethod
    def _check(peppered: bytes, hashed: bytes) -> bool:
        try:
            return bcrypt.checkpw(peppered, hashed)
        except (ValueError, TypeError):
            return False
