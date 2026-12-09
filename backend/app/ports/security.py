"""Ports for passwords and proof files (Stage 1 Figure 6: PasswordHasher, FileStore).

The business rules only see these interfaces. The adapters decide the algorithm
(Argon2id, NFR-04) and where files are kept (a private folder in Stage 2; object
storage such as S3 later), so either can change without touching the rules.
"""

from datetime import datetime
from typing import Protocol


class PasswordHasher(Protocol):
    def hash(self, password: str) -> str:
        """A one-way hash of `password`, safe to store (IT-03)."""
        ...

    def verify(self, password_hash: str | None, password: str) -> bool:
        """True if `password` matches; False for a wrong password or a broken hash.

        `None` means there is no such account: the check still takes as long as a real
        one and returns False, so the answer time does not reveal who has an account."""
        ...


class FileStore(Protocol):
    def save(self, data: bytes, extension: str) -> str:
        """Store a proof file privately and return its key (never a public path)."""
        ...

    def delete(self, key: str) -> None: ...

    def signed_url(self, key: str, now: datetime) -> tuple[str, datetime]:
        """A link to the file that stops working 10 minutes after `now` (IT-04)."""
        ...
