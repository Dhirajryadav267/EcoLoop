"""Supabase Storage client (REST, server side only).

Endpoints mirror the official storage-js client:
- POST   /storage/v1/object/upload/sign/{bucket}/{key}   -> {url: "/object/upload/sign/...?...token=..."}
- PUT    /storage/v1/object/upload/sign/{bucket}/{key}?token=...   (browser uploads here)
- POST   /storage/v1/object/sign/{bucket}/{key} {expiresIn} -> {signedURL}
- GET    /storage/v1/object/{bucket}/{key}
- DELETE /storage/v1/object/{bucket} {prefixes: [...]}
- GET    /storage/v1/bucket/{bucket}

The secret (service-role) key is sent in both ``apikey`` and ``Authorization``
and never leaves the server. Browsers only ever receive short-lived signed URLs.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

import httpx

from app.core.config import get_settings
from app.core.errors import AppError

logger = logging.getLogger(__name__)
TIMEOUT = httpx.Timeout(15.0, connect=5.0)


class StorageUnavailable(AppError):
    def __init__(self, message: str = "File storage is not available right now. Please try again shortly.") -> None:
        super().__init__(503, "storage_unavailable", message)


@dataclass
class BucketInfo:
    public: bool
    file_size_limit: int | None
    allowed_mime_types: list[str] | None


def _config() -> tuple[str, str, str]:
    s = get_settings()
    if not s.storage_configured:
        raise StorageUnavailable("File storage is not configured.")
    return s.SUPABASE_URL.rstrip("/") + "/storage/v1", s.SUPABASE_SERVICE_ROLE_KEY.get_secret_value(), s.SUPABASE_STORAGE_BUCKET


def _headers(key: str) -> dict[str, str]:
    return {"apikey": key, "Authorization": f"Bearer {key}"}


def _path(bucket: str, object_key: str) -> str:
    return f"{quote(bucket)}/{quote(object_key)}"


def _request(method: str, url: str, key: str, **kwargs: Any) -> httpx.Response:
    try:
        res = httpx.request(method, url, headers=_headers(key), timeout=TIMEOUT, **kwargs)
    except httpx.HTTPError as exc:
        logger.exception("Storage request failed", extra={"method": method})
        raise StorageUnavailable() from exc
    return res


def create_signed_upload_url(object_key: str) -> str:
    base, key, bucket = _config()
    res = _request("POST", f"{base}/object/upload/sign/{_path(bucket, object_key)}", key, json={})
    if res.status_code != 200 or "url" not in res.json():
        logger.error("Signed upload URL failed", extra={"status": res.status_code, "body": res.text[:300]})
        raise StorageUnavailable()
    return base + res.json()["url"]


def download(object_key: str, max_bytes: int) -> bytes | None:
    """Fetch an object (None if it doesn't exist). Refuses oversized objects."""
    base, key, bucket = _config()
    try:
        with httpx.stream("GET", f"{base}/object/{_path(bucket, object_key)}", headers=_headers(key), timeout=TIMEOUT) as res:
            if res.status_code in (400, 404):
                return None
            if res.status_code != 200:
                logger.error("Storage download failed", extra={"status": res.status_code})
                raise StorageUnavailable()
            chunks, total = [], 0
            for chunk in res.iter_bytes():
                total += len(chunk)
                if total > max_bytes:
                    raise AppError(413, "file_too_large", "The file is larger than allowed.")
                chunks.append(chunk)
            return b"".join(chunks)
    except httpx.HTTPError as exc:
        raise StorageUnavailable() from exc


def delete(object_keys: list[str]) -> None:
    if not object_keys:
        return
    base, key, bucket = _config()
    res = _request("DELETE", f"{base}/object/{quote(bucket)}", key, json={"prefixes": object_keys})
    if res.status_code not in (200, 204):
        logger.warning("Storage delete failed", extra={"status": res.status_code})


def signed_download_url(object_key: str, expires_in: int = 3600) -> str | None:
    base, key, bucket = _config()
    res = _request("POST", f"{base}/object/sign/{_path(bucket, object_key)}", key, json={"expiresIn": expires_in})
    if res.status_code != 200:
        logger.warning("Signed download URL failed", extra={"status": res.status_code})
        return None
    return base + res.json()["signedURL"]


def signed_download_urls(object_keys: list[str], expires_in: int = 3600) -> dict[str, str]:
    """Sign many objects in one request (POST /object/sign/{bucket} {paths})."""
    if not object_keys:
        return {}
    base, key, bucket = _config()
    res = _request("POST", f"{base}/object/sign/{quote(bucket)}", key, json={"expiresIn": expires_in, "paths": object_keys})
    if res.status_code != 200:
        logger.warning("Batch signing failed", extra={"status": res.status_code})
        return {}
    out: dict[str, str] = {}
    for item in res.json():
        if item.get("signedURL") and item.get("path"):
            out[item["path"]] = base + item["signedURL"]
    return out


def bucket_info() -> BucketInfo:
    base, key, bucket = _config()
    res = _request("GET", f"{base}/bucket/{quote(bucket)}", key)
    if res.status_code != 200:
        raise StorageUnavailable(f"Bucket check failed (HTTP {res.status_code}).")
    data = res.json()
    return BucketInfo(
        public=bool(data.get("public")),
        file_size_limit=data.get("file_size_limit"),
        allowed_mime_types=data.get("allowed_mime_types"),
    )
