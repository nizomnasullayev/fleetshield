from sqlalchemy.orm import Session

from .models import AuditLog, User


def log_action(
    db: Session,
    user: User,
    action: str,
    entity_type: str,
    entity_id: int | None,
    detail: str = "",
) -> None:
    """Record who did what. Added to the session; committed with the caller's change."""
    db.add(
        AuditLog(
            company_id=user.company_id,
            user_id=user.id,
            user_name=user.full_name,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            detail=detail,
        )
    )
