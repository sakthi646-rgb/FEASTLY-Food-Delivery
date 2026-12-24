from flask import has_request_context, request

from app.extensions import db
from app.models import AuditLog, Notification


def log_audit(
    actor_id: int | None,
    action: str,
    entity_type: str,
    entity_id: int | None = None,
    details: dict | None = None,
    ip_address: str | None = None,
) -> AuditLog:
    """Record an administrative or security audit event."""
    ip = ip_address
    if ip is None and has_request_context():
        ip = request.headers.get("X-Forwarded-For", request.remote_addr)
    entry = AuditLog(
        actor_id=actor_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        details=details or {},
        ip_address=ip[:45] if ip else None,
    )
    db.session.add(entry)
    return entry


def create_notification(
    user_id: int,
    title: str,
    message: str,
    notification_type: str = "info",
    link_url: str | None = None,
) -> Notification:
    """Create an in-app notification for a user."""
    notif = Notification(
        user_id=user_id,
        title=title[:150],
        message=message,
        notification_type=notification_type[:40],
        link_url=link_url,
    )
    db.session.add(notif)
    return notif
