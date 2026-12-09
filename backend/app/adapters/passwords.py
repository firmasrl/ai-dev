"""Argon2id password hashing (NFR-04, IT-03), with argon2-cffi.

argon2-cffi's defaults follow RFC 9106's second recommended option (Argon2id,
t=3, m=64 MiB, p=4), which is what the Stage 1 design cites.
"""

from argon2 import PasswordHasher as _Argon2
from argon2 import Type
from argon2.exceptions import InvalidHashError, VerificationError


class Argon2idHasher:
    def __init__(self) -> None:
        self._argon2 = _Argon2(type=Type.ID)

    def hash(self, password: str) -> str:
        return self._argon2.hash(password)

    def verify(self, password_hash: str, password: str) -> bool:
        try:
            return self._argon2.verify(password_hash, password)
        except (VerificationError, InvalidHashError):
            return False
