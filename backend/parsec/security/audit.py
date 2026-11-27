from __future__ import annotations

from typing import Any

from flask import request

from ..extensions import db
from ..models import AuditEvent


def client_ip() -> str | None:
    return (request.remote_addr or "")[:64] or None


def user_agent() -> str | None:
    ua = request.headers.get("User-Agent", "")
    return ua[:200] or None


def record(event: str, user_id: str | None = None, **detail: Any) -> None:
    """Append a security event. Never pass secrets (passwords, tokens) as detail."""
    db.session.add(
        AuditEvent(
            user_id=user_id,
            event=event,
            ip=client_ip(),
            user_agent=user_agent(),
            detail=detail or None,
        )
    )
