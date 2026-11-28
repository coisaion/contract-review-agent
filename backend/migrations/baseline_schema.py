from __future__ import annotations

import sqlalchemy as sa


# Frozen schema snapshot for revision 0001. Do not regenerate this module from
# app.models: future model changes must be represented by new migrations.
BASELINE_METADATA = sa.MetaData()

auth_flows = sa.Table(
    'auth_flows',
    BASELINE_METADATA,
    sa.Column('id', sa.String(40), primary_key=True, nullable=False),
    sa.Column('provider', sa.String(32), primary_key=False, nullable=False),
    sa.Column('state_hash', sa.String(64), primary_key=False, nullable=False),
    sa.Column('payload', sa.JSON(), primary_key=False, nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), primary_key=False, nullable=False),
    sa.Column('used_at', sa.DateTime(timezone=True), primary_key=False, nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), primary_key=False, nullable=False),
)

login_failures = sa.Table(
    'login_failures',
    BASELINE_METADATA,
    sa.Column('id', sa.String(40), primary_key=True, nullable=False),
    sa.Column('limiter_key', sa.String(260), primary_key=False, nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), primary_key=False, nullable=False),
)

rule_sets = sa.Table(
    'rule_sets',
    BASELINE_METADATA,
    sa.Column('id', sa.String(40), primary_key=True, nullable=False),
    sa.Column('contract_type', sa.String(24), primary_key=False, nullable=False),
    sa.Column('name', sa.String(160), primary_key=False, nullable=False),
    sa.Column('published_version_id', sa.String(40), primary_key=False, nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), primary_key=False, nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), primary_key=False, nullable=False),
)

rules = sa.Table(
    'rules',
    BASELINE_METADATA,
    sa.Column('id', sa.String(40), primary_key=True, nullable=False),
    sa.Column('code', sa.String(80), primary_key=False, nullable=False),
    sa.Column('contract_type', sa.String(24), primary_key=False, nullable=False),
    sa.Column('name', sa.String(160), primary_key=False, nullable=False),
    sa.Column('category', sa.String(40), primary_key=False, nullable=False),
    sa.Column('severity', sa.String(16), primary_key=False, nullable=False),
    sa.Column('description', sa.Text(), primary_key=False, nullable=False),
    sa.Column('suggestion', sa.Text(), primary_key=False, nullable=False),
    sa.Column('approver_role', sa.String(32), primary_key=False, nullable=False),
    sa.Column('active', sa.Boolean(), primary_key=False, nullable=False),
    sa.Column('config', sa.JSON(), primary_key=False, nullable=False),
    sa.Column('sort_order', sa.Integer(), primary_key=False, nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), primary_key=False, nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), primary_key=False, nullable=False),
)

users = sa.Table(
    'users',
    BASELINE_METADATA,
    sa.Column('id', sa.String(40), primary_key=True, nullable=False),
    sa.Column('name', sa.String(80), primary_key=False, nullable=False),
    sa.Column('email', sa.String(180), primary_key=False, nullable=True),
    sa.Column('password_hash', sa.String(255), primary_key=False, nullable=True),
    sa.Column('sso_provider', sa.String(32), primary_key=False, nullable=True),
    sa.Column('sso_subject', sa.String(255), primary_key=False, nullable=True),
    sa.Column('role', sa.String(32), primary_key=False, nullable=False),
    sa.Column('title', sa.String(80), primary_key=False, nullable=False),
    sa.Column('initials', sa.String(8), primary_key=False, nullable=False),
    sa.Column('color', sa.String(16), primary_key=False, nullable=False),
    sa.Column('is_active', sa.Boolean(), primary_key=False, nullable=False),
    sa.Column('last_login_at', sa.DateTime(timezone=True), primary_key=False, nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), primary_key=False, nullable=False),
    sa.UniqueConstraint('sso_provider', 'sso_subject', name='uq_user_sso_identity'),
)

approval_templates = sa.Table(
    'approval_templates',
    BASELINE_METADATA,
    sa.Column('id', sa.String(40), primary_key=True, nullable=False),
    sa.Column('name', sa.String(160), primary_key=False, nullable=False),
    sa.Column('contract_type', sa.String(24), primary_key=False, nullable=False),
    sa.Column('priority', sa.Integer(), primary_key=False, nullable=False),
    sa.Column('active', sa.Boolean(), primary_key=False, nullable=False),
    sa.Column('conditions', sa.JSON(), primary_key=False, nullable=False),
    sa.Column('steps', sa.JSON(), primary_key=False, nullable=False),
    sa.Column('created_by', sa.String(40), sa.ForeignKey('users.id'), primary_key=False, nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), primary_key=False, nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), primary_key=False, nullable=False),
)

auth_sessions = sa.Table(
    'auth_sessions',
    BASELINE_METADATA,
    sa.Column('id', sa.String(40), primary_key=True, nullable=False),
    sa.Column('user_id', sa.String(40), sa.ForeignKey('users.id'), primary_key=False, nullable=False),
    sa.Column('token_hash', sa.String(64), primary_key=False, nullable=False),
    sa.Column('csrf_hash', sa.String(64), primary_key=False, nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), primary_key=False, nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), primary_key=False, nullable=False),
    sa.Column('last_seen_at', sa.DateTime(timezone=True), primary_key=False, nullable=False),
    sa.Column('revoked_at', sa.DateTime(timezone=True), primary_key=False, nullable=True),
    sa.Column('user_agent', sa.String(300), primary_key=False, nullable=True),
    sa.Column('ip_address', sa.String(64), primary_key=False, nullable=True),
)

evaluation_runs = sa.Table(
    'evaluation_runs',
    BASELINE_METADATA,
    sa.Column('id', sa.String(40), primary_key=True, nullable=False),
    sa.Column('dataset', sa.String(80), primary_key=False, nullable=False),
    sa.Column('status', sa.String(24), primary_key=False, nullable=False),
    sa.Column('metrics', sa.JSON(), primary_key=False, nullable=False),
    sa.Column('results', sa.JSON(), primary_key=False, nullable=False),
    sa.Column('created_by', sa.String(40), sa.ForeignKey('users.id'), primary_key=False, nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), primary_key=False, nullable=False),
)

password_reset_tokens = sa.Table(
    'password_reset_tokens',
    BASELINE_METADATA,
    sa.Column('id', sa.String(40), primary_key=True, nullable=False),
    sa.Column('user_id', sa.String(40), sa.ForeignKey('users.id'), primary_key=False, nullable=False),
    sa.Column('token_hash', sa.String(64), primary_key=False, nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), primary_key=False, nullable=False),
    sa.Column('used_at', sa.DateTime(timezone=True), primary_key=False, nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), primary_key=False, nullable=False),
)

rule_set_versions = sa.Table(
    'rule_set_versions',
    BASELINE_METADATA,
    sa.Column('id', sa.String(40), primary_key=True, nullable=False),
    sa.Column('rule_set_id', sa.String(40), sa.ForeignKey('rule_sets.id', ondelete='CASCADE'), primary_key=False, nullable=False),
    sa.Column('version_no', sa.Integer(), primary_key=False, nullable=False),
    sa.Column('name', sa.String(180), primary_key=False, nullable=False),
    sa.Column('status', sa.String(24), primary_key=False, nullable=False),
    sa.Column('rules', sa.JSON(), primary_key=False, nullable=False),
    sa.Column('notes', sa.Text(), primary_key=False, nullable=False),
    sa.Column('created_by', sa.String(40), sa.ForeignKey('users.id'), primary_key=False, nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), primary_key=False, nullable=False),
    sa.Column('published_at', sa.DateTime(timezone=True), primary_key=False, nullable=True),
    sa.UniqueConstraint('rule_set_id', 'version_no', name='uq_rule_set_version_no'),
)

contracts = sa.Table(
    'contracts',
    BASELINE_METADATA,
    sa.Column('id', sa.String(40), primary_key=True, nullable=False),
    sa.Column('title', sa.String(240), primary_key=False, nullable=False),
    sa.Column('contract_type', sa.String(24), primary_key=False, nullable=False),
    sa.Column('counterparty', sa.String(200), primary_key=False, nullable=True),
    sa.Column('amount', sa.Float(), primary_key=False, nullable=True),
    sa.Column('currency', sa.String(12), primary_key=False, nullable=True),
    sa.Column('search_text', sa.Text(), primary_key=False, nullable=False),
    sa.Column('status', sa.String(32), primary_key=False, nullable=False),
    sa.Column('risk_level', sa.String(16), primary_key=False, nullable=False),
    sa.Column('owner_id', sa.String(40), sa.ForeignKey('users.id'), primary_key=False, nullable=False),
    sa.Column('legal_owner_id', sa.String(40), sa.ForeignKey('users.id'), primary_key=False, nullable=True),
    sa.Column('assigned_legal_id', sa.String(40), sa.ForeignKey('users.id'), primary_key=False, nullable=True),
    sa.Column('approval_template_id', sa.String(40), sa.ForeignKey('approval_templates.id'), primary_key=False, nullable=True),
    sa.Column('due_at', sa.DateTime(timezone=True), primary_key=False, nullable=True),
    sa.Column('current_approval_step_id', sa.String(40), primary_key=False, nullable=True),
    sa.Column('approval_round', sa.Integer(), primary_key=False, nullable=False),
    sa.Column('processing_status', sa.String(24), primary_key=False, nullable=False),
    sa.Column('latest_version_no', sa.Integer(), primary_key=False, nullable=False),
    sa.Column('page_count', sa.Integer(), primary_key=False, nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), primary_key=False, nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), primary_key=False, nullable=False),
)

rule_simulation_runs = sa.Table(
    'rule_simulation_runs',
    BASELINE_METADATA,
    sa.Column('id', sa.String(40), primary_key=True, nullable=False),
    sa.Column('rule_set_version_id', sa.String(40), sa.ForeignKey('rule_set_versions.id', ondelete='CASCADE'), primary_key=False, nullable=False),
    sa.Column('contract_type', sa.String(24), primary_key=False, nullable=False),
    sa.Column('status', sa.String(24), primary_key=False, nullable=False),
    sa.Column('summary', sa.JSON(), primary_key=False, nullable=False),
    sa.Column('results', sa.JSON(), primary_key=False, nullable=False),
    sa.Column('created_by', sa.String(40), sa.ForeignKey('users.id'), primary_key=False, nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), primary_key=False, nullable=False),
)

audit_events = sa.Table(
    'audit_events',
    BASELINE_METADATA,
    sa.Column('id', sa.String(40), primary_key=True, nullable=False),
    sa.Column('contract_id', sa.String(40), sa.ForeignKey('contracts.id', ondelete='SET NULL'), primary_key=False, nullable=True),
    sa.Column('actor_id', sa.String(40), sa.ForeignKey('users.id'), primary_key=False, nullable=False),
    sa.Column('action', sa.String(80), primary_key=False, nullable=False),
    sa.Column('summary', sa.String(300), primary_key=False, nullable=False),
    sa.Column('detail', sa.JSON(), primary_key=False, nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), primary_key=False, nullable=False),
)

contract_versions = sa.Table(
    'contract_versions',
    BASELINE_METADATA,
    sa.Column('id', sa.String(40), primary_key=True, nullable=False),
    sa.Column('contract_id', sa.String(40), sa.ForeignKey('contracts.id', ondelete='CASCADE'), primary_key=False, nullable=False),
    sa.Column('version_no', sa.Integer(), primary_key=False, nullable=False),
    sa.Column('filename', sa.String(260), primary_key=False, nullable=False),
    sa.Column('mime_type', sa.String(120), primary_key=False, nullable=False),
    sa.Column('size_bytes', sa.Integer(), primary_key=False, nullable=False),
    sa.Column('sha256', sa.String(64), primary_key=False, nullable=False),
    sa.Column('storage_path', sa.String(600), primary_key=False, nullable=False),
    sa.Column('parse_mode', sa.String(24), primary_key=False, nullable=False),
    sa.Column('page_count', sa.Integer(), primary_key=False, nullable=False),
    sa.Column('full_text', sa.Text(), primary_key=False, nullable=False),
    sa.Column('pages', sa.JSON(), primary_key=False, nullable=False),
    sa.Column('clauses', sa.JSON(), primary_key=False, nullable=False),
    sa.Column('extracted_fields', sa.JSON(), primary_key=False, nullable=False),
    sa.Column('rule_results', sa.JSON(), primary_key=False, nullable=False),
    sa.Column('rule_set_version_id', sa.String(40), primary_key=False, nullable=True),
    sa.Column('ocr_confidence', sa.Float(), primary_key=False, nullable=True),
    sa.Column('ocr_page_count', sa.Integer(), primary_key=False, nullable=False),
    sa.Column('parse_warnings', sa.JSON(), primary_key=False, nullable=False),
    sa.Column('risk_score', sa.Integer(), primary_key=False, nullable=False),
    sa.Column('created_by', sa.String(40), sa.ForeignKey('users.id'), primary_key=False, nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), primary_key=False, nullable=False),
    sa.UniqueConstraint('contract_id', 'version_no', name='uq_contract_version_no'),
)

notifications = sa.Table(
    'notifications',
    BASELINE_METADATA,
    sa.Column('id', sa.String(40), primary_key=True, nullable=False),
    sa.Column('user_id', sa.String(40), sa.ForeignKey('users.id'), primary_key=False, nullable=False),
    sa.Column('contract_id', sa.String(40), sa.ForeignKey('contracts.id', ondelete='CASCADE'), primary_key=False, nullable=True),
    sa.Column('type', sa.String(40), primary_key=False, nullable=False),
    sa.Column('title', sa.String(160), primary_key=False, nullable=False),
    sa.Column('message', sa.Text(), primary_key=False, nullable=False),
    sa.Column('dedupe_key', sa.String(180), primary_key=False, nullable=True),
    sa.Column('read_at', sa.DateTime(timezone=True), primary_key=False, nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), primary_key=False, nullable=False),
    sa.UniqueConstraint('dedupe_key'),
)

approval_steps = sa.Table(
    'approval_steps',
    BASELINE_METADATA,
    sa.Column('id', sa.String(40), primary_key=True, nullable=False),
    sa.Column('contract_id', sa.String(40), sa.ForeignKey('contracts.id', ondelete='CASCADE'), primary_key=False, nullable=False),
    sa.Column('version_id', sa.String(40), sa.ForeignKey('contract_versions.id', ondelete='CASCADE'), primary_key=False, nullable=False),
    sa.Column('round_no', sa.Integer(), primary_key=False, nullable=False),
    sa.Column('step_no', sa.Integer(), primary_key=False, nullable=False),
    sa.Column('role_required', sa.String(32), primary_key=False, nullable=False),
    sa.Column('assignee_id', sa.String(40), sa.ForeignKey('users.id'), primary_key=False, nullable=True),
    sa.Column('delegated_from_id', sa.String(40), sa.ForeignKey('users.id'), primary_key=False, nullable=True),
    sa.Column('escalated_from_id', sa.String(40), sa.ForeignKey('users.id'), primary_key=False, nullable=True),
    sa.Column('escalation_user_id', sa.String(40), sa.ForeignKey('users.id'), primary_key=False, nullable=True),
    sa.Column('escalation_after_hours', sa.Float(), primary_key=False, nullable=True),
    sa.Column('status', sa.String(24), primary_key=False, nullable=False),
    sa.Column('due_at', sa.DateTime(timezone=True), primary_key=False, nullable=True),
    sa.Column('started_at', sa.DateTime(timezone=True), primary_key=False, nullable=True),
    sa.Column('completed_at', sa.DateTime(timezone=True), primary_key=False, nullable=True),
    sa.Column('decision', sa.String(24), primary_key=False, nullable=True),
    sa.Column('comment', sa.Text(), primary_key=False, nullable=True),
    sa.Column('reminded_at', sa.DateTime(timezone=True), primary_key=False, nullable=True),
    sa.Column('escalated_at', sa.DateTime(timezone=True), primary_key=False, nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), primary_key=False, nullable=False),
    sa.UniqueConstraint('contract_id', 'round_no', 'step_no', name='uq_approval_step_round_no'),
)

approvals = sa.Table(
    'approvals',
    BASELINE_METADATA,
    sa.Column('id', sa.String(40), primary_key=True, nullable=False),
    sa.Column('contract_id', sa.String(40), sa.ForeignKey('contracts.id', ondelete='CASCADE'), primary_key=False, nullable=False),
    sa.Column('version_id', sa.String(40), sa.ForeignKey('contract_versions.id', ondelete='CASCADE'), primary_key=False, nullable=False),
    sa.Column('reviewer_id', sa.String(40), sa.ForeignKey('users.id'), primary_key=False, nullable=False),
    sa.Column('step_id', sa.String(40), primary_key=False, nullable=True),
    sa.Column('round_no', sa.Integer(), primary_key=False, nullable=False),
    sa.Column('decision', sa.String(24), primary_key=False, nullable=False),
    sa.Column('comment', sa.Text(), primary_key=False, nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), primary_key=False, nullable=False),
)

processing_jobs = sa.Table(
    'processing_jobs',
    BASELINE_METADATA,
    sa.Column('id', sa.String(40), primary_key=True, nullable=False),
    sa.Column('contract_id', sa.String(40), sa.ForeignKey('contracts.id', ondelete='CASCADE'), primary_key=False, nullable=False),
    sa.Column('version_id', sa.String(40), sa.ForeignKey('contract_versions.id', ondelete='CASCADE'), primary_key=False, nullable=False),
    sa.Column('kind', sa.String(40), primary_key=False, nullable=False),
    sa.Column('status', sa.String(24), primary_key=False, nullable=False),
    sa.Column('progress', sa.Integer(), primary_key=False, nullable=False),
    sa.Column('error', sa.Text(), primary_key=False, nullable=True),
    sa.Column('attempts', sa.Integer(), primary_key=False, nullable=False),
    sa.Column('payload', sa.JSON(), primary_key=False, nullable=False),
    sa.Column('created_by', sa.String(40), sa.ForeignKey('users.id'), primary_key=False, nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), primary_key=False, nullable=False),
    sa.Column('started_at', sa.DateTime(timezone=True), primary_key=False, nullable=True),
    sa.Column('completed_at', sa.DateTime(timezone=True), primary_key=False, nullable=True),
)

risk_findings = sa.Table(
    'risk_findings',
    BASELINE_METADATA,
    sa.Column('id', sa.String(40), primary_key=True, nullable=False),
    sa.Column('version_id', sa.String(40), sa.ForeignKey('contract_versions.id', ondelete='CASCADE'), primary_key=False, nullable=False),
    sa.Column('rule_code', sa.String(80), primary_key=False, nullable=False),
    sa.Column('title', sa.String(200), primary_key=False, nullable=False),
    sa.Column('severity', sa.String(16), primary_key=False, nullable=False),
    sa.Column('summary', sa.Text(), primary_key=False, nullable=False),
    sa.Column('quote', sa.Text(), primary_key=False, nullable=True),
    sa.Column('page', sa.Integer(), primary_key=False, nullable=False),
    sa.Column('clause_ref', sa.String(120), primary_key=False, nullable=True),
    sa.Column('suggestion', sa.Text(), primary_key=False, nullable=False),
    sa.Column('approver_role', sa.String(32), primary_key=False, nullable=False),
    sa.Column('status', sa.String(24), primary_key=False, nullable=False),
    sa.Column('status_note', sa.Text(), primary_key=False, nullable=True),
    sa.Column('updated_by', sa.String(40), sa.ForeignKey('users.id'), primary_key=False, nullable=True),
    sa.Column('evidence_hash', sa.String(64), primary_key=False, nullable=True),
    sa.Column('inherited_from_risk_id', sa.String(40), primary_key=False, nullable=True),
    sa.Column('inherited_from_version_id', sa.String(40), primary_key=False, nullable=True),
    sa.Column('inherited_at', sa.DateTime(timezone=True), primary_key=False, nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), primary_key=False, nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), primary_key=False, nullable=False),
)

sa.Index('ix_auth_flows_state_hash', auth_flows.c.state_hash, unique=True)
sa.Index('ix_auth_flows_provider', auth_flows.c.provider, unique=False)
sa.Index('ix_login_failures_created_at', login_failures.c.created_at, unique=False)
sa.Index('ix_login_failures_limiter_key', login_failures.c.limiter_key, unique=False)
sa.Index('ix_rule_sets_contract_type', rule_sets.c.contract_type, unique=True)
sa.Index('ix_rules_code', rules.c.code, unique=True)
sa.Index('ix_rules_contract_type', rules.c.contract_type, unique=False)
sa.Index('ix_users_sso_subject', users.c.sso_subject, unique=False)
sa.Index('ix_users_email', users.c.email, unique=True)
sa.Index('ix_users_role', users.c.role, unique=False)
sa.Index('ix_users_sso_provider', users.c.sso_provider, unique=False)
sa.Index('ix_approval_templates_contract_type', approval_templates.c.contract_type, unique=False)
sa.Index('ix_approval_templates_active', approval_templates.c.active, unique=False)
sa.Index('ix_auth_sessions_user_id', auth_sessions.c.user_id, unique=False)
sa.Index('ix_auth_sessions_expires_at', auth_sessions.c.expires_at, unique=False)
sa.Index('ix_auth_sessions_token_hash', auth_sessions.c.token_hash, unique=True)
sa.Index('ix_password_reset_tokens_token_hash', password_reset_tokens.c.token_hash, unique=True)
sa.Index('ix_password_reset_tokens_user_id', password_reset_tokens.c.user_id, unique=False)
sa.Index('ix_rule_set_versions_rule_set_id', rule_set_versions.c.rule_set_id, unique=False)
sa.Index('ix_rule_set_versions_status', rule_set_versions.c.status, unique=False)
sa.Index('ix_contracts_processing_status', contracts.c.processing_status, unique=False)
sa.Index('ix_contracts_owner_id', contracts.c.owner_id, unique=False)
sa.Index('ix_contracts_updated_at', contracts.c.updated_at, unique=False)
sa.Index('ix_contracts_status', contracts.c.status, unique=False)
sa.Index('ix_contracts_created_at', contracts.c.created_at, unique=False)
sa.Index('ix_contracts_amount', contracts.c.amount, unique=False)
sa.Index('ix_contracts_contract_type', contracts.c.contract_type, unique=False)
sa.Index('ix_rule_simulation_runs_contract_type', rule_simulation_runs.c.contract_type, unique=False)
sa.Index('ix_rule_simulation_runs_rule_set_version_id', rule_simulation_runs.c.rule_set_version_id, unique=False)
sa.Index('ix_audit_events_actor_id', audit_events.c.actor_id, unique=False)
sa.Index('ix_audit_events_contract_id', audit_events.c.contract_id, unique=False)
sa.Index('ix_audit_events_created_at', audit_events.c.created_at, unique=False)
sa.Index('ix_audit_events_action', audit_events.c.action, unique=False)
sa.Index('ix_contract_versions_rule_set_version_id', contract_versions.c.rule_set_version_id, unique=False)
sa.Index('ix_contract_versions_contract_id', contract_versions.c.contract_id, unique=False)
sa.Index('ix_notifications_user_id', notifications.c.user_id, unique=False)
sa.Index('ix_notifications_type', notifications.c.type, unique=False)
sa.Index('ix_notifications_created_at', notifications.c.created_at, unique=False)
sa.Index('ix_notifications_contract_id', notifications.c.contract_id, unique=False)
sa.Index('ix_approval_steps_round_no', approval_steps.c.round_no, unique=False)
sa.Index('ix_approval_steps_contract_id', approval_steps.c.contract_id, unique=False)
sa.Index('ix_approval_steps_status', approval_steps.c.status, unique=False)
sa.Index('ix_approvals_contract_id', approvals.c.contract_id, unique=False)
sa.Index('ix_approvals_step_id', approvals.c.step_id, unique=False)
sa.Index('ix_processing_jobs_contract_id', processing_jobs.c.contract_id, unique=False)
sa.Index('ix_processing_jobs_status', processing_jobs.c.status, unique=False)
sa.Index('ix_processing_jobs_version_id', processing_jobs.c.version_id, unique=False)
sa.Index('ix_risk_findings_rule_code', risk_findings.c.rule_code, unique=False)
sa.Index('ix_risk_findings_evidence_hash', risk_findings.c.evidence_hash, unique=False)
sa.Index('ix_risk_findings_severity', risk_findings.c.severity, unique=False)
sa.Index('ix_risk_findings_version_id', risk_findings.c.version_id, unique=False)
