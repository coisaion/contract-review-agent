export const ROLE_SUBMITTER = "submitter";
export const ROLE_LEGAL = "legal";
export const ROLE_LEGAL_LEAD = "legal_lead";
export const ROLE_FINANCE = "finance";
export const ROLE_ADMIN = "admin";

export const LEAD_ROLES = new Set([ROLE_LEGAL_LEAD, ROLE_ADMIN]);
export const RISK_REVIEWER_ROLES = new Set([
  ROLE_LEGAL,
  ROLE_LEGAL_LEAD,
  ROLE_ADMIN,
]);

export function queueStatusForRole(role) {
  return role === ROLE_SUBMITTER ? "CHANGES_REQUESTED" : "PENDING_REVIEW";
}

export function canManageRules(role) {
  return role === ROLE_ADMIN;
}
