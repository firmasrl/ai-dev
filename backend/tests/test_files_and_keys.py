"""Proof files and the signing key, without the database (NFR-04, IT-04)."""

import io
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi import UploadFile

from app.adapters.files import LocalFileStore
from app.api.completions import MAX_PHOTO_BYTES, photo_extension, read_photo
from app.config import Settings
from app.domain.errors import RuleViolation

NOW = datetime(2026, 12, 7, 10, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    ("start", "extension"),
    [
        (b"\xff\xd8\xff\xe0rest", "jpg"),
        (b"\x89PNG\r\n\x1a\nrest", "png"),
        (b"RIFF\x00\x00\x00\x00WEBPrest", "webp"),
    ],
)
def test_the_first_bytes_decide_the_type(start: bytes, extension: str) -> None:
    assert photo_extension(start) == extension


@pytest.mark.parametrize("data", [b"GIF89a", b"RIFF\x00\x00\x00\x00WAVE", b"%PDF-1.7"])
def test_other_files_are_refused(data: bytes) -> None:
    with pytest.raises(RuleViolation, match="JPEG, PNG or WebP"):
        photo_extension(data)


def test_read_photo_limits() -> None:
    assert read_photo(None) is None
    assert read_photo(UploadFile(io.BytesIO(b""))) is None  # an empty file field
    exactly = b"\xff\xd8\xff" + b"0" * (MAX_PHOTO_BYTES - 3)
    assert read_photo(UploadFile(io.BytesIO(exactly))) == (exactly, "jpg")
    with pytest.raises(RuleViolation, match="at most 10 MB"):
        read_photo(UploadFile(io.BytesIO(exactly + b"0")))


def test_file_store_keeps_its_own_keys_only(tmp_path: Path) -> None:
    store = LocalFileStore(tmp_path, b"key")
    key = store.save(b"data", "png")
    assert store.path_for(key).read_bytes() == b"data"
    with pytest.raises(ValueError, match="Unsupported"):
        store.save(b"data", "exe")
    with pytest.raises(ValueError, match="Not a proof file key"):
        store.path_for("../../.env")
    store.delete(key)
    store.delete(key)  # deleting twice is harmless
    assert not store.path_for(key).exists()


def test_a_link_is_bound_to_its_key_time_and_secret(tmp_path: Path) -> None:
    store = LocalFileStore(tmp_path, b"key")
    other = LocalFileStore(tmp_path, b"another key")
    key = store.save(b"data", "jpg")
    url, expires_at = store.signed_url(key, NOW)
    assert expires_at == NOW + timedelta(minutes=10)
    query = dict(part.split("=") for part in url.split("?")[1].split("&"))
    expires, sig = int(query["expires"]), query["sig"]

    assert store.link_is_valid(key, expires, sig, NOW + timedelta(minutes=9, seconds=59))
    assert not store.link_is_valid(key, expires, sig, NOW + timedelta(minutes=10))
    assert not store.link_is_valid(key, expires + 60, sig, NOW)
    assert not other.link_is_valid(key, expires, sig, NOW)
    assert not store.link_is_valid("not-a-key", expires, sig, NOW)


def test_the_signing_key_is_required_outside_development() -> None:
    url = "postgresql+psycopg://user:pw@127.0.0.1/db"
    assert Settings(database_url=url, secret_key="s3cret").signing_key == b"s3cret"
    local = Settings(database_url=url, app_env="development", secret_key=None)
    assert len(local.signing_key) == 32  # random for this run of the server
    production = Settings(database_url=url, app_env="production", secret_key=None)
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        _ = production.signing_key
