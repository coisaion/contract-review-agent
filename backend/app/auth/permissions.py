from __future__ import annotations

from app.constants import (
    LEAD_ROLES,
    ROLE_ADMIN,
    ROLE_FINANCE,
    ROLE_LEGAL,
    ROLE_LEGAL_LEAD,
)
from app.models import Contract, User


ACTIVE_APPROVAL_STEP_STATUSES = {"PENDING", "WAITING"}


def can_view_contract(user: User, contract: Contract) -> bool:
    if user.role == ROLE_ADMIN:
        return True
    if contract.owner_id == user.id:
        return True
    if user.role == ROLE_LEGAL:
        if contract.assigned_legal_id == user.id or contract.legal_owner_id == user.id:
            return True
        if any(
            step.assignee_id == user.id
            and step.role_required == ROLE_LEGAL
            and step.status in ACTIVE_APPROVAL_STEP_STATUSES
            for step in contract.approval_steps
        ):
            return True
    if user.role == ROLE_LEGAL_LEAD:
        return True
    if user.role == ROLE_FINANCE:
        return any(
            step.assignee_id == user.id and step.role_required == ROLE_FINANCE
            for step in contract.approval_steps
        )
    return False


def can_manage_rules(user: User) -> bool:
    return user.role == ROLE_ADMIN


def can_view_global_audit(user: User) -> bool:
    return user.role in LEAD_ROLES
