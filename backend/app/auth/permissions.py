from __future__ import annotations

from app.models import Contract, User


REVIEW_ROLES = {"legal", "legal_lead", "finance", "admin"}
ASSIGNMENT_ROLES = {"legal_lead", "admin"}
UPLOAD_ROLES = {"submitter", "admin"}
RULE_ADMIN_ROLES = {"admin"}
AUDIT_ROLES = {"admin", "legal_lead"}


def can_view_contract(user: User, contract: Contract) -> bool:
    if user.role == "admin":
        return True
    if contract.owner_id == user.id:
        return True
    if user.role == "legal" and (
        contract.assigned_legal_id == user.id or contract.legal_owner_id == user.id
    ):
        return True
    if user.role == "legal_lead":
        return True
    if user.role == "finance":
        return any(
            step.assignee_id == user.id and step.role_required == "finance"
            for step in contract.approval_steps
        )
    return False


def can_upload_revision(user: User, contract: Contract) -> bool:
    return user.role == "admin" or contract.owner_id == user.id


def can_submit(user: User, contract: Contract) -> bool:
    return user.role == "admin" or contract.owner_id == user.id


def can_assign(user: User) -> bool:
    return user.role in ASSIGNMENT_ROLES


def can_manage_rules(user: User) -> bool:
    return user.role in RULE_ADMIN_ROLES


def can_view_global_audit(user: User) -> bool:
    return user.role in AUDIT_ROLES
