from __future__ import annotations

from fastapi import Request

from app.core.config import get_settings


def client_ip(request: Request) -> str | None:
    """Client IP. Behind Vercel's proxy the first X-Forwarded-For entry is the
    client; elsewhere the header could be spoofed, so use the socket peer."""
    if get_settings().on_vercel:
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded:
            return forwarded.split(",")[0].strip()[:64]
    return request.client.host[:64] if request.client else None


def user_agent(request: Request) -> str | None:
    ua = request.headers.get("user-agent")
    return ua[:512] if ua else None
