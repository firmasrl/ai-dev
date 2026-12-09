"""Proof photos through 10-minute signed links (contract §2 Completion; NFR-04, IT-04)."""

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import FileResponse

from app.api.deps import ClockDep, FilesDep

router = APIRouter(tags=["files"])

MEDIA_TYPES = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp"}


@router.get("/files/{key}")
def proof_file(key: str, expires: int, sig: str, files: FilesDep, clock: ClockDep) -> FileResponse:
    """The link itself is the permission: it was issued after the AccessPolicy check."""
    if not files.link_is_valid(key, expires, sig, clock.now()):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "This link has expired. Open the goal again."
        )
    path = files.path_for(key)
    if not path.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This photo no longer exists.")
    return FileResponse(
        path,
        media_type=MEDIA_TYPES[key.rsplit(".", 1)[1]],
        headers={
            "Cache-Control": "private, max-age=600",  # no shared caches; not past the link
            "X-Content-Type-Options": "nosniff",
        },
    )
