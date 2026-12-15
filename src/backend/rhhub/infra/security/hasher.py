"""BCrypt (custo 12): só o hash. Roda em thread, porque gasta ~250 ms de CPU."""

import asyncio

import bcrypt


class BcryptPasswordHasher:
    ROUNDS = 12

    def hash_sync(self, password: str) -> str:
        return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(self.ROUNDS)).decode()

    def matches_sync(self, password: str | None, hashed: str | None) -> bool:
        if password is None or hashed is None:
            return False
        try:
            return bcrypt.checkpw(password.encode("utf-8"), hashed.encode())
        except ValueError:
            return False

    async def hash(self, password: str) -> str:
        return await asyncio.to_thread(self.hash_sync, password)

    async def matches(self, password: str | None, hashed: str | None) -> bool:
        return await asyncio.to_thread(self.matches_sync, password, hashed)
