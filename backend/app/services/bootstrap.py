from __future__ import annotations

import re
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.passwords import hash_password, validate_password_strength
from app.constants import ROLE_ADMIN
from app.models import User
from app.services.rule_sets import seed_rule_sets
from app.services.seed import seed_approval_templates, seed_reference_data


def _normalize_email(email: str) -> str:
    value = email.strip().lower()
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", value):
        raise ValueError("管理员邮箱格式无效")
    return value


def bootstrap_production(
    db: Session,
    *,
    email: str,
    name: str,
    password: str,
) -> tuple[User, bool]:
    admin = db.scalar(
        select(User)
        .where(User.role == ROLE_ADMIN, User.is_active.is_(True))
        .order_by(User.created_at)
        .limit(1)
    )
    created = False
    if admin is None:
        normalized_email = _normalize_email(email)
        display_name = name.strip()[:80] or normalized_email.split("@", 1)[0]
        validate_password_strength(
            password,
            email=normalized_email,
            name=display_name,
        )
        admin = User(
            id=f"usr_{uuid.uuid4().hex[:12]}",
            name=display_name,
            email=normalized_email,
            password_hash=hash_password(password),
            role=ROLE_ADMIN,
            title="系统管理员",
            initials=display_name[:1] or "管",
            color="#b44d32",
            is_active=True,
        )
        db.add(admin)
        db.flush()
        created = True

    seed_reference_data(db, include_demo_users=False)
    seed_approval_templates(db, created_by=admin)
    seed_rule_sets(db, admin_id=admin.id)
    db.commit()
    return admin, created
