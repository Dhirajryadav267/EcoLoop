"""Two-step uploads that never pass file bytes through the API.

1. ``start_upload`` checks the declared type/size and returns a short-lived
   signed URL; the browser PUTs the file straight to Supabase Storage.
2. ``complete_upload`` downloads the object, checks the real bytes (magic
   number, decodability, size, dimensions), records the result and deletes
   anything that fails. Only READY files can be attached to records.

Storage keys are generated server side (``{purpose}/{user}/{uuid}.{ext}``);
user-supplied filenames are never used.
"""

from __future__ import annotations

import io
import logging
import uuid
from dataclasses import dataclass
from datetime import timedelta

from PIL import Image, UnidentifiedImageError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import as_utc, utcnow
from app.models.files import FilePurpose, FileStatus, StoredFile
from app.models.identity import User
from app.services import audit, rate_limit, storage

logger = logging.getLogger(__name__)

IMAGE_TYPES = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
DOCUMENT_TYPES = {**IMAGE_TYPES, "application/pdf": "pdf"}
ALLOWED = {
    FilePurpose.FOOD_PHOTO: IMAGE_TYPES,
    FilePurpose.EWASTE_PHOTO: IMAGE_TYPES,
    FilePurpose.ORG_DOCUMENT: DOCUMENT_TYPES,
}
PIL_FORMATS = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}
MIN_SIDE, MAX_SIDE = 64, 10_000
MAX_PIXELS = 40_000_000  # guards against decompression bombs
UPLOAD_URL_MINUTES = 10  # Supabase signed upload URLs are valid for 2 hours; we expire ours sooner

Image.MAX_IMAGE_PIXELS = MAX_PIXELS


@dataclass
class UploadTicket:
    file: StoredFile
    upload_url: str


def start_upload(db: Session, user: User, purpose: FilePurpose, content_type: str, size_bytes: int, ip: str | None) -> UploadTicket:
    settings = get_settings()
    allowed = ALLOWED[purpose]
    if content_type not in allowed:
        raise AppError(422, "unsupported_type", f"Unsupported file type. Use {', '.join(sorted(set(allowed.values())))}.")
    if size_bytes <= 0 or size_bytes > settings.MAX_UPLOAD_BYTES:
        raise AppError(413, "file_too_large", f"Files must be under {settings.MAX_UPLOAD_BYTES // (1024 * 1024)} MB.")
    rate_limit.hit(db, f"upload:user:{user.id}", limit=30, window_seconds=3600)

    key = f"{purpose.value}/{user.id}/{uuid.uuid4().hex}.{allowed[content_type]}"
    url = storage.create_signed_upload_url(key)
    file = StoredFile(owner_user_id=user.id, purpose=purpose.value, storage_key=key,
                      declared_content_type=content_type, status=FileStatus.PENDING.value)
    db.add(file)
    audit.record(db, "file.upload_started", actor_id=user.id, entity_type="file", entity_id=None,
                 details={"purpose": purpose.value}, ip=ip)
    db.commit()
    return UploadTicket(file=file, upload_url=url)


def inspect_bytes(data: bytes, purpose: FilePurpose) -> tuple[str, int | None, int | None]:
    """Return (content_type, width, height) or raise if the bytes aren't acceptable."""
    if data[:5] == b"%PDF-":
        if "application/pdf" not in ALLOWED[purpose]:
            raise AppError(422, "unsupported_type", "PDF files aren't accepted here.")
        return "application/pdf", None, None
    try:
        with Image.open(io.BytesIO(data)) as img:
            fmt = img.format
            width, height = img.size
            img.verify()  # structural check without full decode
        with Image.open(io.BytesIO(data)) as img:
            img.load()  # full decode catches truncated files
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError) as exc:
        raise AppError(422, "invalid_file", "The file isn't a valid image.") from exc
    content_type = PIL_FORMATS.get(fmt or "")
    if content_type is None or content_type not in ALLOWED[purpose]:
        raise AppError(422, "unsupported_type", "Use a JPEG, PNG or WebP image.")
    if min(width, height) < MIN_SIDE or max(width, height) > MAX_SIDE:
        raise AppError(422, "invalid_dimensions", f"Images must be between {MIN_SIDE} and {MAX_SIDE} pixels per side.")
    return content_type, width, height


def complete_upload(db: Session, user: User, file_id: uuid.UUID, ip: str | None) -> StoredFile:
    settings = get_settings()
    file = db.scalar(select(StoredFile).where(StoredFile.id == file_id, StoredFile.owner_user_id == user.id))
    if file is None:
        raise AppError(404, "not_found", "Upload not found.")
    if file.status == FileStatus.READY.value:
        return file
    if file.status == FileStatus.REJECTED.value:
        raise AppError(422, "invalid_file", "This upload was rejected. Please upload the file again.")
    if as_utc(file.created_at) < utcnow() - timedelta(hours=2):
        raise AppError(410, "upload_expired", "This upload expired. Please upload the file again.")

    data = storage.download(file.storage_key, settings.MAX_UPLOAD_BYTES)
    if data is None:
        raise AppError(409, "upload_missing", "The file hasn't finished uploading yet.")
    try:
        content_type, width, height = inspect_bytes(data, FilePurpose(file.purpose))
    except AppError:
        file.status = FileStatus.REJECTED.value
        db.commit()
        storage.delete([file.storage_key])
        audit.record(db, "file.rejected", actor_id=user.id, entity_type="file", entity_id=file.id, ip=ip)
        db.commit()
        raise
    file.content_type, file.width, file.height = content_type, width, height
    file.size_bytes = len(data)
    file.status = FileStatus.READY.value
    file.verified_at = utcnow()
    db.commit()
    return file


def require_ready_file(db: Session, user: User, file_id: uuid.UUID, purpose: FilePurpose) -> StoredFile:
    file = db.scalar(select(StoredFile).where(StoredFile.id == file_id, StoredFile.owner_user_id == user.id))
    if file is None or file.purpose != purpose.value or file.status != FileStatus.READY.value:
        raise AppError(422, "invalid_file", "Upload the photo again before saving.")
    return file


def view_url(file: StoredFile | None) -> str | None:
    """Short-lived link for showing a file; None if storage is unavailable."""
    if file is None or file.status != FileStatus.READY.value:
        return None
    try:
        return storage.signed_download_url(file.storage_key, expires_in=3600)
    except AppError:
        return None


def view_urls(files: list[StoredFile]) -> dict[uuid.UUID, str]:
    """Short-lived links for many files with one storage request."""
    ready = [f for f in files if f.status == FileStatus.READY.value]
    if not ready:
        return {}
    try:
        signed = storage.signed_download_urls([f.storage_key for f in ready], expires_in=3600)
    except AppError:
        return {}
    return {f.id: signed[f.storage_key] for f in ready if f.storage_key in signed}
