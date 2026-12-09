"""Argon2id password hashing (NFR-04, IT-03), with argon2-cffi.

argon2-cffi's defaults follow RFC 9106's second recommended option (Argon2id,
t=3, m=64 MiB, p=4), which is what the Stage 1 design cites.
"""

import secrets
import threading
from functools import cached_property

from argon2 import PasswordHasher as _Argon2
from argon2 import Type
from argon2.exceptions import InvalidHashError, VerificationError

# Each hash takes 64 MiB of memory. At most this many run at once; a burst of log-in
# attempts waits here instead of exhausting the server's memory.
_HASH_SLOTS = threading.BoundedSemaphore(4)


class Argon2idHasher:
    def __init__(self) -> None:
        self._argon2 = _Argon2(type=Type.ID)

    def hash(self, password: str) -> str:
        with _HASH_SLOTS:
            return self._argon2.hash(password)

    def verify(self, password_hash: str | None, password: str) -> bool:
        stored = self._decoy if password_hash is None else password_hash
        try:
            with _HASH_SLOTS:
                matched = self._argon2.verify(stored, password)
        except (VerificationError, InvalidHashError):
            return False
        return matched and password_hash is not None

    @cached_property
    def _decoy(self) -> str:
        """The hash of a random password nobody knows, made with the same settings."""
        return self.hash(secrets.token_urlsafe(16))
