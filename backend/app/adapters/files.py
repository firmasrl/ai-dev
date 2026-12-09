"""LocalFileStore: proof photos in a private folder, reached only through signed links.

Stage 1 names an S3FileStore. Stage 2 keeps the files on the server's own disk
instead, behind the same FileStore port, so moving to object storage later is a new
adapter and nothing else (Stage 3 backlog).

Privacy (NFR-04, IT-04):
- The folder is outside the web app; nothing serves it as static files.
- A link is `/v1/files/<key>?expires=<unix time>&sig=<HMAC-SHA256>`. Changing the key
  or the time breaks the signature, and the link stops working 10 minutes after it
  was issued. The membership check happens when the link is issued (AccessPolicy).
"""

import hashlib
import hmac
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

from app.domain.localtime import as_utc

LINK_LIFETIME = timedelta(minutes=10)
EXTENSIONS = frozenset({"jpg", "png", "webp"})
_KEY = re.compile(r"[0-9a-f]{32}\.(?:jpg|png|webp)")


class LocalFileStore:
    def __init__(self, root: Path, secret: bytes) -> None:
        self.root = root
        self._secret = secret

    # ------------------------------------------------------------------ storing
    def save(self, data: bytes, extension: str) -> str:
        if extension not in EXTENSIONS:
            raise ValueError(f"Unsupported file type: {extension}")
        key = f"{uuid4().hex}.{extension}"
        self.root.mkdir(parents=True, exist_ok=True)
        self.path_for(key).write_bytes(data)
        return key

    def delete(self, key: str) -> None:
        self.path_for(key).unlink(missing_ok=True)

    def path_for(self, key: str) -> Path:
        """The file's place on disk. Only keys this store made are accepted (no `../`)."""
        if not _KEY.fullmatch(key):
            raise ValueError("Not a proof file key.")
        return self.root / key

    # ------------------------------------------------------------------ links
    def _signature(self, key: str, expires: int) -> str:
        message = f"{key}:{expires}".encode()
        return hmac.new(self._secret, message, hashlib.sha256).hexdigest()

    def signed_url(self, key: str, now: datetime) -> tuple[str, datetime]:
        expires_at = as_utc(now) + LINK_LIFETIME
        expires = int(expires_at.timestamp())
        sig = self._signature(key, expires)
        return f"/v1/files/{key}?expires={expires}&sig={sig}", expires_at

    def link_is_valid(self, key: str, expires: int, sig: str, now: datetime) -> bool:
        """True only for an untouched link that has not expired yet."""
        if not _KEY.fullmatch(key):
            return False
        if not hmac.compare_digest(self._signature(key, expires), sig):
            return False
        return as_utc(now) < datetime.fromtimestamp(expires, UTC)
