from __future__ import annotations


ROLE_SUBMITTER = "submitter"
ROLE_LEGAL = "legal"
ROLE_LEGAL_LEAD = "legal_lead"
ROLE_FINANCE = "finance"
ROLE_ADMIN = "admin"

ALL_ROLES = frozenset(
    {
        ROLE_SUBMITTER,
        ROLE_LEGAL,
        ROLE_LEGAL_LEAD,
        ROLE_FINANCE,
        ROLE_ADMIN,
    }
)
REVIEWER_ROLES = frozenset(
    {
        ROLE_LEGAL,
        ROLE_LEGAL_LEAD,
        ROLE_FINANCE,
        ROLE_ADMIN,
    }
)
LEAD_ROLES = frozenset({ROLE_LEGAL_LEAD, ROLE_ADMIN})
WORKFLOW_STEP_ROLES = frozenset(
    {
        ROLE_LEGAL,
        ROLE_LEGAL_LEAD,
        ROLE_FINANCE,
    }
)

ROLE_LABELS = {
    ROLE_SUBMITTER: "提交人",
    ROLE_LEGAL: "法务",
    ROLE_LEGAL_LEAD: "法务主管",
    ROLE_FINANCE: "财务",
    ROLE_ADMIN: "管理员",
}
APPROVAL_ROLE_LABELS = {
    ROLE_LEGAL: "法务",
    ROLE_LEGAL_LEAD: "法务主管",
    ROLE_FINANCE: "财务",
}

CONTRACT_TYPES = frozenset({"NDA", "PROCUREMENT", "SERVICE"})
RISK_LEVELS = frozenset({"HIGH", "MEDIUM", "LOW", "CLEAR"})
