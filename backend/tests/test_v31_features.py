from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path

from fastapi.testclient import TestClient
from pydantic import ValidationError
import pytest
from sqlalchemy import select

from app.auth.service import CSRF_COOKIE, AuthService, hash_password
from app.auth.sso import OidcProvider, map_sso_role
from app.api.notifications import _session_is_valid
from app.application.scheduler import process_approval_deadlines
from app.config import Settings
from app.database import Base, build_session_factory, create_database_engine
from app.main import create_app
from app.models import (
    ApprovalTemplate,
    ApprovalStep,
    AuthSession,
    AuthFlow,
    LoginFailure,
    Notification,
    Rule,
    RuleSet,
    User,
)
from app.services.bootstrap import bootstrap_production
from app.services.email import EmailService
from app.services.seed import seed_reference_data
from app.services.redaction import validate_real_dataset_payload
from scripts.import_real_evaluation import main as import_real_dataset
from tests.conftest import EMAILS, login, make_docx


NDA_TEXT = """
保密协议
甲方：上海启明科技有限公司
乙方：北京远山数据有限公司
第一条 保密信息
保密信息指双方在合作中披露并标注为保密的技术和经营信息。
第二条 保密期限
保密期限为十年。
第三条 保密义务
仅乙方承担保密义务，未经甲方同意不得披露。
第四条 争议解决
双方应友好协商解决争议。
"""


def _upload(client, title="NDA 测试", counterparty="北京远山数据有限公司"):
    text = NDA_TEXT.replace("北京远山数据有限公司", counterparty)
    response = client.post(
        "/api/contracts",
        data={"title": title, "contract_type_hint": "NDA"},
        files={
            "file": (
                "nda.docx",
                make_docx(text),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_login_rate_limit_is_persisted_across_app_restart(tmp_path):
    settings = Settings(
        seed_demo=False,
        database_url=f"sqlite:///{(tmp_path / 'rate.db').as_posix()}",
        data_dir=tmp_path / "data",
        task_mode="inline",
        login_rate_limit_attempts=2,
        approval_scheduler_enabled=False,
    )
    app = create_app(settings)
    with TestClient(app) as first:
        for _ in range(2):
            response = first.post(
                "/api/auth/login",
                json={"email": EMAILS["submitter"], "password": "wrong"},
            )
            assert response.status_code == 401
        with app.state.session_factory() as db:
            assert db.query(LoginFailure).count() == 2
    with TestClient(app) as second:
        blocked = second.post(
            "/api/auth/login",
            json={"email": EMAILS["submitter"], "password": "Demo123!"},
        )
        assert blocked.status_code == 429


def test_production_bootstrap_creates_admin_rules_and_templates(tmp_path):
    settings = Settings(
        environment="production",
        auto_create_schema=False,
        seed_demo=False,
        app_secret="x" * 48,
        database_url=f"sqlite:///{(tmp_path / 'bootstrap.db').as_posix()}",
        data_dir=tmp_path / "data",
        password_reset_expose_token=False,
        password_reset_enabled=False,
        metrics_enabled=False,
        approval_scheduler_enabled=False,
    )
    engine = create_database_engine(settings.database_url)
    Base.metadata.create_all(engine)
    session_factory = build_session_factory(engine)
    with session_factory() as db:
        admin, created = bootstrap_production(
            db,
            email="admin@company.example",
            name="企业管理员",
            password="Bootstrap!2026",
        )
        assert created is True
        assert admin.role == "admin"
        assert db.query(RuleSet).count() == 3
        assert db.query(ApprovalTemplate).count() == 8

        existing, created_again = bootstrap_production(
            db,
            email="ignored@company.example",
            name="忽略",
            password="Ignored!2026",
        )
        assert created_again is False
        assert existing.id == admin.id
        assert db.query(RuleSet).count() == 3
        assert db.query(ApprovalTemplate).count() == 8
    engine.dispose()

    app = create_app(settings)
    with TestClient(app) as bootstrap_client:
        response = bootstrap_client.post(
            "/api/auth/login",
            json={
                "email": "admin@company.example",
                "password": "Bootstrap!2026",
            },
        )
        assert response.status_code == 200, response.text


def test_csrf_strong_password_reset_and_session_revocation(client):
    user = login(client, "submitter")
    client.headers.pop("X-CSRF-Token", None)
    blocked_logout = client.post("/api/auth/logout")
    assert blocked_logout.status_code == 403
    client.headers["X-CSRF-Token"] = client.cookies.get(CSRF_COOKIE)

    weak = client.post(
        "/api/auth/change-password",
        json={"current_password": "Demo123!", "new_password": "short"},
    )
    assert weak.status_code == 422
    changed = client.post(
        "/api/auth/change-password",
        json={
            "current_password": "Demo123!",
            "new_password": "Q7!mature-Harbor-2026",
        },
    )
    assert changed.status_code == 200, changed.text
    assert client.get("/api/auth/me").status_code == 401

    relogin_after_change = client.post(
        "/api/auth/login",
        json={"email": EMAILS["submitter"], "password": "Q7!mature-Harbor-2026"},
    )
    assert relogin_after_change.status_code == 200
    client.headers["X-CSRF-Token"] = client.cookies.get(CSRF_COOKIE)
    second_login = client.post(
        "/api/auth/login",
        json={"email": EMAILS["submitter"], "password": "Q7!mature-Harbor-2026"},
    )
    assert second_login.status_code == 200
    client.headers["X-CSRF-Token"] = client.cookies.get(CSRF_COOKIE)
    sessions = client.get("/api/auth/sessions")
    assert sessions.status_code == 200
    assert len(sessions.json()) >= 2
    assert any(item["current"] for item in sessions.json())
    revoked = client.post("/api/auth/sessions/revoke-others")
    assert revoked.status_code == 200

    forgot = client.post(
        "/api/auth/password/forgot",
        json={"email": EMAILS["submitter"]},
    )
    assert forgot.status_code == 200
    token = forgot.json()["reset_token"]
    assert token
    reset = client.post(
        "/api/auth/password/reset",
        json={"token": token, "new_password": "V8!quiet-Cedar-2026"},
    )
    assert reset.status_code == 200, reset.text
    relogin = client.post(
        "/api/auth/login",
        json={"email": EMAILS["submitter"], "password": "V8!quiet-Cedar-2026"},
    )
    assert relogin.status_code == 200
    assert relogin.json()["user"]["id"] == user["id"]


def test_sse_session_validity_rechecks_revocation(client):
    user = login(client, "submitter")
    with client.app.state.session_factory() as db:
        session = db.scalar(
            select(AuthSession)
            .where(AuthSession.user_id == user["id"])
            .order_by(AuthSession.created_at.desc())
        )
        assert _session_is_valid(db, session.id, user["id"]) is True
        session.revoked_at = datetime.now(timezone.utc)
        db.commit()
        assert _session_is_valid(db, session.id, user["id"]) is False


def test_password_reset_email_delivery(tmp_path, monkeypatch):
    settings = Settings(
        seed_demo=False,
        password_reset_expose_token=False,
        password_reset_enabled=True,
        smtp_host="smtp.example.local",
        smtp_from="noreply@example.local",
        database_url=f"sqlite:///{(tmp_path / 'reset-email.db').as_posix()}",
        data_dir=tmp_path / "data",
        task_requeue_enabled=False,
        approval_scheduler_enabled=False,
    )
    delivered = {}

    def capture_delivery(self, *, recipient, reset_url):
        delivered["recipient"] = recipient
        delivered["reset_url"] = reset_url

    monkeypatch.setattr(EmailService, "send_password_reset", capture_delivery)
    app = create_app(settings)
    with TestClient(app) as client:
        known = client.post(
            "/api/auth/password/forgot",
            json={"email": EMAILS["submitter"]},
        )
        unknown = client.post(
            "/api/auth/password/forgot",
            json={"email": "unknown@example.local"},
        )

    assert known.status_code == 200
    assert unknown.status_code == 200
    assert known.json() == unknown.json()
    assert known.json()["delivery"] == "accepted"
    assert known.json()["reset_token"] is None
    assert delivered["recipient"] == EMAILS["submitter"]
    assert "reset_token=" in delivered["reset_url"]


def test_production_cookie_is_secure(tmp_path):
    settings = Settings(
        seed_demo=False,
        environment="production",
        app_secret="p" * 64,
        metrics_enabled=False,
        auto_create_schema=False,
        password_reset_expose_token=False,
        password_reset_enabled=False,
        database_url=f"sqlite:///{(tmp_path / 'secure.db').as_posix()}",
        data_dir=tmp_path / "data",
        task_mode="inline",
        approval_scheduler_enabled=False,
    )
    engine = create_database_engine(settings.database_url)
    Base.metadata.create_all(engine)
    with build_session_factory(engine)() as db:
        seed_reference_data(db)
    engine.dispose()
    app = create_app(settings)
    with TestClient(app) as secure_client:
        response = secure_client.post(
            "/api/auth/login",
            json={"email": EMAILS["submitter"], "password": "Demo123!"},
        )
        assert response.status_code == 200
        cookie = response.headers["set-cookie"].lower()
        assert "secure" in cookie
        assert "httponly" in cookie


def test_reference_seed_does_not_reactivate_disabled_users(tmp_path):
    settings = Settings(
        seed_demo=False,
        database_url=f"sqlite:///{(tmp_path / 'seed-boundary.db').as_posix()}",
        data_dir=tmp_path / "data",
        task_mode="inline",
        approval_scheduler_enabled=False,
    )
    engine = create_database_engine(settings.database_url)
    Base.metadata.create_all(engine)
    session_factory = build_session_factory(engine)
    with session_factory() as db:
        seed_reference_data(db)
        user = db.get(User, "user-admin")
        user.is_active = False
        db.commit()
        seed_reference_data(db)
        db.refresh(user)
        assert user.is_active is False
    engine.dispose()


def test_production_rejects_debug_reset_and_runtime_schema_creation():
    with pytest.raises(ValidationError):
        Settings(
            environment="production",
            app_secret="p" * 64,
            auto_create_schema=False,
            password_reset_expose_token=True,
        )
    with pytest.raises(ValidationError):
        Settings(
            environment="production",
            app_secret="p" * 64,
            auto_create_schema=True,
            password_reset_expose_token=False,
        )


def test_alembic_baseline_uses_frozen_schema_snapshot():
    migration = (
        Path(__file__).resolve().parents[1]
        / "migrations"
        / "versions"
        / "0001_v2_baseline.py"
    ).read_text(encoding="utf-8")
    assert "BASELINE_METADATA" in migration
    assert "app.models" not in migration
    assert "app.database import Base" not in migration


def test_search_pagination_summary_and_metrics(client):
    login(client, "submitter")
    first = _upload(client, title="星海保密项目", counterparty="星海科技有限公司")
    _upload(client, title="远山数据项目", counterparty="远山数据有限公司")

    search = client.get(
        "/api/contracts/search",
        params={"q": "星海", "page": 1, "page_size": 1},
    )
    assert search.status_code == 200, search.text
    assert search.json()["total"] == 1
    assert search.json()["items"][0]["id"] == first["id"]

    paged = client.get(
        "/api/contracts/search",
        params={"page": 1, "page_size": 1, "contract_type": "NDA"},
    )
    assert paged.status_code == 200
    assert paged.json()["total"] == 2
    assert paged.json()["pages"] == 2
    assert len(paged.json()["items"]) == 1

    summary = client.get("/api/contracts/summary")
    assert summary.status_code == 200
    assert summary.json()["total"] == 2

    assert client.get("/api/health").status_code == 200
    metrics = client.get("/api/metrics")
    assert metrics.status_code == 200
    assert "contract_review_http_requests_total" in metrics.text
    assert "contract_review_approvals_pending" in metrics.text


def test_user_directory_hides_email_and_metrics_requires_header(client, tmp_path):
    login(client, "submitter")
    users = client.get("/api/users")
    assert users.status_code == 200
    assert users.json()
    assert all("email" not in user for user in users.json())
    config = client.get("/api/system/config")
    assert config.status_code == 200
    assert config.json()["max_upload_mb"] == 20

    settings = Settings(
        seed_demo=False,
        database_url=f"sqlite:///{(tmp_path / 'metrics-token.db').as_posix()}",
        data_dir=tmp_path / "metrics-data",
        task_mode="inline",
        approval_scheduler_enabled=False,
        metrics_token="review-metrics-token",
    )
    app = create_app(settings)
    with TestClient(app) as metrics_client:
        assert metrics_client.get("/api/metrics?token=review-metrics-token").status_code == 401
        assert metrics_client.get(
            "/api/metrics",
            headers={"Authorization": "Bearer review-metrics-token"},
        ).status_code == 200


def test_approval_template_selection_update_and_transfer(client):
    login(client, "admin")
    created = client.post(
        "/api/admin/approval-templates",
        json={
            "name": "NDA 财务快速审批",
            "contract_type": "NDA",
            "priority": 1,
            "active": True,
            "conditions": {},
            "steps": [
                {
                    "role": "finance",
                    "escalate_to_user_id": "user-legal-lead",
                    "timeout_hours": 24,
                }
            ],
        },
    )
    assert created.status_code == 201, created.text
    template = created.json()
    invalid = client.patch(
        f"/api/admin/approval-templates/{template['id']}",
        json={"steps": [{"role": "finance"}, {"role": "finance"}]},
    )
    assert invalid.status_code == 422

    login(client, "submitter")
    contract = _upload(client)
    submitted = client.post(
        f"/api/contracts/{contract['id']}/submit",
        json={"comment": "请按配置流程审批"},
    )
    assert submitted.status_code == 200, submitted.text
    detail = submitted.json()
    assert detail["approval_template_id"] == template["id"]
    assert detail["current_approval_step"]["role_required"] == "finance"
    assert detail["current_approval_step"]["escalation_user"]["id"] == "user-legal-lead"
    assert detail["current_approval_step"]["escalation_after_hours"] == 24

    with client.app.state.session_factory() as db:
        db.add(
            User(
                id="user-finance-2",
                name="备用财务",
                email="finance2@example.local",
                password_hash=hash_password("Demo123!"),
                role="finance",
                title="财务审批人",
                initials="财",
                color="#49627d",
                is_active=True,
            )
        )
        db.commit()
    login(client, "finance")
    transferred = client.post(
        f"/api/contracts/{contract['id']}/approval-steps/"
        f"{detail['current_approval_step']['id']}/transfer",
        json={"target_user_id": "user-finance-2", "note": "分工调整，请代为审批"},
    )
    assert transferred.status_code == 200, transferred.text
    current = transferred.json()["current_approval_step"]
    assert current["assignee"]["id"] == "user-finance-2"
    assert current["delegated_from"]["id"] == "user-finance"


def test_legal_approval_transfer_grants_target_visibility(client):
    with client.app.state.session_factory() as db:
        db.add(
            User(
                id="user-legal-2",
                name="李法务",
                email="legal2@example.local",
                password_hash=hash_password("Demo123!"),
                role="legal",
                title="法务审批人",
                initials="李",
                color="#49627d",
                is_active=True,
            )
        )
        db.commit()

    login(client, "submitter")
    contract = _upload(client)
    submitted = client.post(
        f"/api/contracts/{contract['id']}/submit",
        json={"comment": "请法务审阅"},
    )
    assert submitted.status_code == 200, submitted.text
    step_id = submitted.json()["current_approval_step"]["id"]

    login(client, "legal")
    transferred = client.post(
        f"/api/contracts/{contract['id']}/approval-steps/{step_id}/transfer",
        json={"target_user_id": "user-legal-2", "note": "请代为审阅"},
    )
    assert transferred.status_code == 200, transferred.text

    logged_in = client.post(
        "/api/auth/login",
        json={"email": "legal2@example.local", "password": "Demo123!"},
    )
    assert logged_in.status_code == 200, logged_in.text
    client.headers["X-CSRF-Token"] = logged_in.json()["csrf_token"]
    detail = client.get(f"/api/contracts/{contract['id']}")
    assert detail.status_code == 200, detail.text
    closed = client.post(
        f"/api/contracts/{contract['id']}/approvals",
        json={"decision": "APPROVED", "comment": "同意进入下一审批节点"},
    )
    assert closed.status_code == 201, closed.text


def test_approval_template_preview_reports_winner_and_shadowing(client):
    login(client, "submitter")
    contract = _upload(client)
    login(client, "admin")
    preview = client.post(
        "/api/admin/approval-templates/preview",
        json={
            "contract_id": contract["id"],
            "name": "预览用模板",
            "contract_type": "NDA",
            "priority": 1,
            "active": True,
            "conditions": {},
            "steps": [{"role": "finance"}],
        },
    )
    assert preview.status_code == 200, preview.text
    assert preview.json()["would_be_selected"] is True
    assert preview.json()["selected_template"]["source"] == "candidate"

    shadowed = client.post(
        "/api/admin/approval-templates/preview",
        json={
            "contract_id": contract["id"],
            "name": "低优先级模板",
            "contract_type": "NDA",
            "priority": 900,
            "active": True,
            "conditions": {},
            "steps": [{"role": "legal"}],
        },
    )
    assert shadowed.status_code == 200, shadowed.text
    assert shadowed.json()["candidate_matches"] is True
    assert shadowed.json()["would_be_selected"] is False
    assert shadowed.json()["blocked_by"]["name"]


def test_submit_requires_matching_template_without_hidden_fallback(client):
    login(client, "submitter")
    contract = _upload(client)
    with client.app.state.session_factory() as db:
        templates = list(db.scalars(select(ApprovalTemplate)))
        for template in templates:
            template.active = False
        db.commit()
    response = client.post(
        f"/api/contracts/{contract['id']}/submit",
        json={"comment": "请按配置流程审批"},
    )
    assert response.status_code == 409
    assert "审批模板" in response.json()["detail"]


def test_production_startup_does_not_seed_demo_accounts(tmp_path):
    settings = Settings(
        environment="production",
        app_secret="p" * 64,
        metrics_enabled=False,
        auto_create_schema=False,
        password_reset_expose_token=False,
        password_reset_enabled=False,
        seed_demo=False,
        database_url=f"sqlite:///{(tmp_path / 'production-empty.db').as_posix()}",
        data_dir=tmp_path / "production-data",
        approval_scheduler_enabled=False,
    )
    engine = create_database_engine(settings.database_url)
    Base.metadata.create_all(engine)
    engine.dispose()
    app = create_app(settings)
    with TestClient(app):
        with app.state.session_factory() as db:
            assert list(db.scalars(select(User))) == []
            assert list(db.scalars(select(Rule))) == []
            assert list(db.scalars(select(ApprovalTemplate))) == []
            assert list(db.scalars(select(RuleSet))) == []


def test_real_redacted_dataset_validation_and_sso_role_mapping():
    valid = {
        "dataset_id": "authorized-001",
        "dataset_kind": "real_redacted",
        "source_authorization_ref": "DPA-2026-001",
        "consent_confirmed": True,
        "redaction_verified": True,
        "cases": [
            {
                "id": "case-1",
                "contract_type": "NDA",
                "text": "双方签署保密协议，保密期限为三年，争议适用中华人民共和国法律。",
                "expected": {
                    "fields": {"governing_law": "中华人民共和国法律"},
                    "risk_codes": ["NDA-TERM"],
                    "evidence_terms": {"NDA-TERM": ["保密期限为三年"]},
                },
            }
        ],
    }
    validate_real_dataset_payload(valid)
    invalid = {
        **valid,
        "cases": [
            {
                **valid["cases"][0],
                "text": valid["cases"][0]["text"] + " 联系人电话 13800138000",
            }
        ],
    }
    try:
        validate_real_dataset_payload(invalid)
    except ValueError as exc:
        assert "mobile_phone" in str(exc)
    else:
        raise AssertionError("unredacted phone number must be rejected")

    mapping = '{"legal_group":"legal","lead_group":"legal_lead"}'
    assert map_sso_role(["legal_group"], mapping, "submitter") == "legal"
    assert map_sso_role([], mapping, "finance") == "finance"


def test_saml_default_role_uses_saml_setting(client):
    client.app.state.settings.oidc_default_role = "submitter"
    client.app.state.settings.saml_default_role = "legal"
    with client.app.state.session_factory() as db:
        user, _session, _csrf = AuthService(
            db,
            client.app.state.settings,
        ).upsert_sso_user(
            provider="saml",
            subject="saml-default-role-user",
            email="saml-default@example.local",
            name="SAML 默认角色",
            role=None,
            email_verified=True,
        )
    assert user.role == "legal"


def test_overdue_approval_is_escalated_idempotently(client):
    login(client, "submitter")
    contract = _upload(client)
    due = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
    submitted = client.post(
        f"/api/contracts/{contract['id']}/submit",
        json={"comment": "历史审批，已超时", "due_at": due},
    )
    assert submitted.status_code == 200
    with client.app.state.session_factory() as db:
        changed = process_approval_deadlines(db, client.app.state.settings)
        assert changed >= 1
        changed_again = process_approval_deadlines(db, client.app.state.settings)
        assert changed_again == 0
        step = db.scalar(
            select(ApprovalStep).where(
                ApprovalStep.contract_id == contract["id"],
                ApprovalStep.status == "PENDING",
            )
        )
        assert step.role_required == "legal_lead"
        assert step.escalated_from_id == "user-legal"
        notifications = list(
            db.scalars(
                select(Notification).where(
                    Notification.contract_id == contract["id"],
                    Notification.type == "APPROVAL_ESCALATED",
                )
            )
        )
        assert len(notifications) == 1


def test_oidc_login_uses_state_pkce_and_public_status(client, monkeypatch):
    settings = client.app.state.settings
    settings.oidc_enabled = True
    settings.oidc_issuer = "https://idp.example.test"
    settings.oidc_client_id = "contract-review"
    monkeypatch.setattr(
        OidcProvider,
        "_metadata",
        lambda self: {
            "issuer": "https://idp.example.test",
            "authorization_endpoint": "https://idp.example.test/authorize",
            "token_endpoint": "https://idp.example.test/token",
            "jwks_uri": "https://idp.example.test/jwks",
        },
    )
    status = client.get("/api/auth/sso/status")
    assert status.status_code == 200
    assert status.json()["oidc_enabled"] is True
    response = client.get("/api/auth/sso/oidc/login", follow_redirects=False)
    assert response.status_code == 302
    location = response.headers["location"]
    assert "code_challenge_method=S256" in location
    assert "state=" in location
    with client.app.state.session_factory() as db:
        flow = db.scalar(select(AuthFlow).where(AuthFlow.provider == "oidc"))
        assert flow is not None
        assert flow.payload["code_verifier"]


def test_real_redacted_manifest_imports_text_cases(tmp_path, monkeypatch):
    manifest = {
        "dataset_id": "authorized-import",
        "source_authorization_ref": "DPA-2026-002",
        "consent_confirmed": True,
        "redaction_verified": True,
        "cases": [
            {
                "id": "case-1",
                "title": "已脱敏 NDA",
                "contract_type": "NDA",
                "text": "双方签署保密协议，保密期限为三年，争议适用中华人民共和国法律。",
                "expected": {
                    "fields": {"governing_law": "中华人民共和国法律"},
                    "risk_codes": ["NDA-TERM"],
                },
            }
        ],
    }
    manifest_path = tmp_path / "manifest.json"
    output_path = tmp_path / "approved.json"
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False),
        encoding="utf-8",
    )
    monkeypatch.setattr(
        "sys.argv",
        [
            "import_real_evaluation",
            str(manifest_path),
            "--output",
            str(output_path),
        ],
    )
    assert import_real_dataset() == 0
    imported = json.loads(output_path.read_text(encoding="utf-8"))
    assert imported["dataset_kind"] == "real_redacted"
    assert imported["cases"][0]["text"].startswith("双方签署保密协议")
