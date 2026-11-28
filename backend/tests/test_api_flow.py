from __future__ import annotations

from datetime import datetime, timedelta, timezone
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import time

import fitz
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

import app.application.contract_service as contract_service_module
import app.api.contracts as contracts_api_module
import app.parsers.document_parser as document_parser_module
import app.tasks.runner as task_runner_module
from app.config import Settings
from app.main import create_app
from app.auth.passwords import hash_password
from app.models import Contract, ContractVersion, ProcessingJob, RiskFinding, User
from app.parsers.ocr import (
    OcrError,
    OcrResult,
    OcrTimeoutError,
    configure_ocr_concurrency,
    ocr_pdf_pages,
)
from app.tasks.runner import TaskEnqueueError, requeue_stale_processing_jobs
from tests.conftest import login, make_docx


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

NDA_REVISED_SAME_RISK = NDA_TEXT.replace(
    "保密信息指双方在合作中披露并标注为保密的技术和经营信息。",
    "保密信息指双方在合作中披露并标注为保密的技术、经营信息和报价。",
)

PROCUREMENT_TEXT = """
采购合同
甲方：上海启明科技有限公司
乙方：江南精密制造有限公司
第一条 合同标的
乙方向甲方供应精密传感器组件，合同金额：人民币1,280,000元。
第二条 付款
甲方应在收到发票后90日内支付货款。
第三条 期限
本合同自动续约，期限届满前60日未通知不续约的自动续期。
第四条 责任
供应商承担无限责任。
第五条 争议解决
双方应友好协商解决争议。
"""


def upload(client, text=NDA_TEXT, contract_type="NDA", title="测试保密协议"):
    response = client.post(
        "/api/contracts",
        data={"title": title, "contract_type_hint": contract_type},
        files={
            "file": (
                "contract.docx",
                make_docx(text),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_auth_required_login_me_and_logout(client):
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["checks"] == {
        "database": "ok",
        "redis": "not_required",
        "worker": "not_required",
    }
    assert client.get("/api/contracts").status_code == 401
    login_response = client.post(
        "/api/auth/login",
        json={"email": "submitter@example.local", "password": "Demo123!"},
    )
    assert "httponly" in login_response.headers["set-cookie"].lower()
    user = login_response.json()["user"]
    assert user["email"] == "submitter@example.local"
    client.headers["X-CSRF-Token"] = client.cookies.get("contract_review_csrf")
    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["user"]["role"] == "submitter"
    assert client.post("/api/auth/logout").status_code == 200
    assert client.get("/api/auth/me").status_code == 401


def test_login_failure_is_generic(client):
    response = client.post(
        "/api/auth/login",
        json={"email": "submitter@example.local", "password": "wrong-password"},
    )
    assert response.status_code == 401
    assert response.json()["detail"] == "邮箱或密码错误"


def test_async_upload_review_and_reports(client):
    login(client, "submitter")
    contract = upload(client)
    assert contract["processing_status"] == "COMPLETED"
    assert contract["current_version"]["parse_mode"] == "DOCX_TEXT"
    assert contract["current_version"]["rule_set_version_id"]
    assert contract["processing_jobs"][0]["status"] == "COMPLETED"
    assert any(item["rule_code"] == "NDA-TERM" for item in contract["current_version"]["risks"])

    pdf = client.get(f"/api/contracts/{contract['id']}/reports/review?output_format=pdf")
    assert pdf.status_code == 200
    assert pdf.headers["content-type"].startswith("application/pdf")
    assert pdf.content.startswith(b"%PDF")
    docx = client.get(f"/api/contracts/{contract['id']}/reports/review?output_format=docx")
    assert docx.status_code == 200
    assert docx.content.startswith(b"PK")
    detail = client.get(f"/api/contracts/{contract['id']}").json()
    assert any(item["action"] == "REPORT_EXPORTED" for item in detail["audit_events"])
    memo = client.get(f"/api/contracts/{contract['id']}/reports/memo?output_format=pdf")
    assert memo.status_code == 409
    assert not list(client.app.state.settings.export_dir.glob("*"))


def test_multi_level_approval_assignment_reminder_and_notifications(client):
    login(client, "submitter")
    contract = upload(client, PROCUREMENT_TEXT, "PROCUREMENT", "高金额采购合同")
    due = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
    submitted = client.post(
        f"/api/contracts/{contract['id']}/submit",
        json={"comment": "请法务与财务审阅。", "due_at": due},
    )
    assert submitted.status_code == 200, submitted.text
    payload = submitted.json()
    assert payload["status"] == "PENDING_REVIEW"
    assert [step["role_required"] for step in payload["approval_steps"]] == [
        "legal",
        "finance",
        "legal_lead",
    ]

    login(client, "legal")
    legal_decision = client.post(
        f"/api/contracts/{contract['id']}/approvals",
        json={"decision": "APPROVED", "comment": "法务条款已确认。"},
    )
    assert legal_decision.status_code == 201, legal_decision.text
    assert legal_decision.json()["current_approval_step"]["role_required"] == "finance"
    login(client, "finance")
    assert (
        client.post(
            f"/api/contracts/{contract['id']}/remind",
            json={"message": "财务越权催办"},
        ).status_code
        == 403
    )
    finance_decision = client.post(
        f"/api/contracts/{contract['id']}/approvals",
        json={"decision": "APPROVED", "comment": "预算与付款条件已确认。"},
    )
    assert finance_decision.status_code == 201
    assert finance_decision.json()["current_approval_step"]["role_required"] == "legal_lead"

    login(client, "legal_lead")
    assert (
        client.post(
            f"/api/contracts/{contract['id']}/remind",
            json={"message": "请尽快完成主管审批。"},
        ).status_code
        == 200
    )
    approved = client.post(
        f"/api/contracts/{contract['id']}/approvals",
        json={"decision": "APPROVED", "comment": "同意签署。"},
    )
    assert approved.status_code == 201
    assert approved.json()["status"] == "APPROVED"
    notifications = client.get("/api/notifications")
    assert notifications.status_code == 200
    assert notifications.json()["unread_count"] >= 1


def test_legal_lead_can_assign_legal(client):
    login(client, "submitter")
    contract = upload(client)
    client.post(
        f"/api/contracts/{contract['id']}/submit",
        json={"comment": "提交审批"},
    )
    login(client, "legal_lead")
    users = client.get("/api/users").json()
    legal = next(item for item in users if item["role"] == "legal")
    response = client.patch(
        f"/api/contracts/{contract['id']}/assignment",
        json={
            "assigned_legal_id": legal["id"],
            "due_at": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(),
        },
    )
    assert response.status_code == 200, response.text
    assert response.json()["assigned_legal"]["id"] == legal["id"]


def test_submit_rejects_missing_wrong_role_or_inactive_legal(client):
    login(client, "submitter")
    missing = upload(client, title="缺失法务")
    response = client.post(
        f"/api/contracts/{missing['id']}/submit",
        json={"comment": "指定法务", "assigned_legal_id": "missing-user"},
    )
    assert response.status_code == 422
    detail = client.get(f"/api/contracts/{missing['id']}").json()
    assert detail["status"] == "DRAFT"
    assert detail["approval_round"] == 0
    wrong_role = upload(client, title="角色错误")
    response = client.post(
        f"/api/contracts/{wrong_role['id']}/submit",
        json={"comment": "指定法务", "assigned_legal_id": "user-admin"},
    )
    assert response.status_code == 422


def test_risk_update_requires_contract_scope_and_legal_role(client):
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
    contract = upload(client, title="风险权限测试")
    submitted = client.post(
        f"/api/contracts/{contract['id']}/submit",
        json={"comment": "请法务审阅"},
    )
    assert submitted.status_code == 200, submitted.text
    with client.app.state.session_factory() as db:
        risk = db.scalar(
            select(RiskFinding)
            .join(ContractVersion)
            .where(ContractVersion.contract_id == contract["id"])
        )
        risk_id = risk.id

    second_legal = client.post(
        "/api/auth/login",
        json={"email": "legal2@example.local", "password": "Demo123!"},
    )
    assert second_legal.status_code == 200
    client.headers["X-CSRF-Token"] = second_legal.json()["csrf_token"]
    assert client.get(f"/api/contracts/{contract['id']}").status_code == 403
    forbidden_legal = client.patch(
        f"/api/contracts/{contract['id']}/risks/{risk_id}",
        json={"status": "ACCEPTED", "note": "未授权修改"},
    )
    assert forbidden_legal.status_code == 403

    login(client, "finance")
    forbidden_finance = client.patch(
        f"/api/contracts/{contract['id']}/risks/{risk_id}",
        json={"status": "ACCEPTED", "note": "财务不应修改风险"},
    )
    assert forbidden_finance.status_code == 403

    login(client, "legal")
    allowed = client.patch(
        f"/api/contracts/{contract['id']}/risks/{risk_id}",
        json={"status": "ACCEPTED", "note": "已确认风险可接受"},
    )
    assert allowed.status_code == 200, allowed.text


def test_risk_status_is_inherited_across_versions(client):
    login(client, "submitter")
    contract = upload(client)
    risk = next(
        item
        for item in contract["current_version"]["risks"]
        if item["rule_code"] == "NDA-TERM"
    )
    login(client, "legal_lead")
    legal_user = next(
        item for item in client.get("/api/users").json() if item["role"] == "legal"
    )
    assigned = client.patch(
        f"/api/contracts/{contract['id']}/assignment",
        json={"assigned_legal_id": legal_user["id"], "due_at": None},
    )
    assert assigned.status_code == 200, assigned.text
    login(client, "legal")
    updated = client.patch(
        f"/api/contracts/{contract['id']}/risks/{risk['id']}",
        json={"status": "ACCEPTED", "note": "业务负责人已确认十年期限。"},
    )
    assert updated.status_code == 200
    login(client, "submitter")
    revised = client.post(
        f"/api/contracts/{contract['id']}/versions",
        data={"contract_type_hint": "NDA"},
        files={
            "file": (
                "contract-v2.docx",
                make_docx(NDA_REVISED_SAME_RISK),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert revised.status_code == 200, revised.text
    inherited = next(
        item
        for item in revised.json()["current_version"]["risks"]
        if item["rule_code"] == "NDA-TERM"
    )
    assert inherited["status"] == "ACCEPTED"
    assert inherited["inherited_from_risk_id"] == risk["id"]
    assert inherited["inherited_from_version_id"] == contract["current_version"]["id"]
    memo = client.get(
        f"/api/contracts/{contract['id']}/reports/memo?output_format=docx"
    )
    assert memo.status_code == 200
    assert memo.content.startswith(b"PK")


def test_permissions_and_pdf_text(client):
    login(client, "legal")
    response = client.post(
        "/api/contracts",
        data={"title": "无权限", "contract_type_hint": "NDA"},
        files={
            "file": (
                "nda.docx",
                make_docx(NDA_TEXT),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert response.status_code == 403
    login(client, "submitter")
    document = fitz.open()
    page = document.new_page()
    page.insert_text(
        (72, 72),
        "SERVICE AGREEMENT\nParty A: Example A\nParty B: Example B\n"
        "The service agreement is governed by the laws of the People's Republic of China. "
        "The service fee is payable within 30 days.",
        fontsize=10,
    )
    pdf_bytes = document.tobytes()
    document.close()
    response = client.post(
        "/api/contracts",
        data={"title": "PDF 服务合同", "contract_type_hint": "SERVICE"},
        files={"file": ("service.pdf", BytesIO(pdf_bytes), "application/pdf")},
    )
    assert response.status_code == 201, response.text
    assert response.json()["current_version"]["parse_mode"] == "PDF_TEXT"


def test_pending_contract_cannot_upload_new_version(client):
    login(client, "submitter")
    contract = upload(client)
    submitted = client.post(
        f"/api/contracts/{contract['id']}/submit",
        json={"comment": "提交审批"},
    )
    assert submitted.status_code == 200
    files_before = list(
        (client.app.state.settings.data_dir / "uploads").rglob("*.*")
    )
    response = client.post(
        f"/api/contracts/{contract['id']}/versions",
        data={"contract_type_hint": "NDA"},
        files={
            "file": (
                "nda-v2.docx",
                make_docx(NDA_REVISED_SAME_RISK),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert response.status_code == 409
    assert "审批中" in response.json()["detail"]
    files_after = list(
        (client.app.state.settings.data_dir / "uploads").rglob("*.*")
    )
    assert files_after == files_before
    detail = client.get(f"/api/contracts/{contract['id']}").json()
    assert detail["status"] == "PENDING_REVIEW"
    assert detail["latest_version_no"] == 1


def test_revision_parse_failure_rolls_back_to_previous_version(client):
    login(client, "submitter")
    contract = upload(client)
    response = client.post(
        f"/api/contracts/{contract['id']}/versions",
        data={"contract_type_hint": "NDA"},
        files={
            "file": (
                "broken-v2.docx",
                b"PK\x03\x04broken-office-package",
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert response.status_code == 422
    detail = client.get(f"/api/contracts/{contract['id']}").json()
    assert detail["status"] == "DRAFT"
    assert detail["processing_status"] == "COMPLETED"
    assert detail["latest_version_no"] == 1
    assert detail["version_count"] == 1
    assert not list((client.app.state.settings.data_dir / "uploads").rglob("broken-v2*"))


def test_approved_contract_risk_is_immutable(client):
    login(client, "submitter")
    contract = upload(client)
    client.post(
        f"/api/contracts/{contract['id']}/submit",
        json={"comment": "提交审批"},
    )
    login(client, "legal")
    first_approval = client.post(
        f"/api/contracts/{contract['id']}/approvals",
        json={"decision": "APPROVED", "comment": "同意签署。"},
    )
    assert first_approval.status_code == 201
    login(client, "legal_lead")
    approved = client.post(
        f"/api/contracts/{contract['id']}/approvals",
        json={"decision": "APPROVED", "comment": "主管确认。"},
    )
    assert approved.status_code == 201
    assert approved.json()["status"] == "APPROVED"
    risk = approved.json()["current_version"]["risks"][0]
    updated = client.patch(
        f"/api/contracts/{contract['id']}/risks/{risk['id']}",
        json={"status": "ACCEPTED", "note": "试图修改已批准版本"},
    )
    assert updated.status_code == 409
    assert "最终审批结论" in updated.json()["detail"]
    detail = client.get(f"/api/contracts/{contract['id']}").json()
    current_risk = next(
        item for item in detail["current_version"]["risks"] if item["id"] == risk["id"]
    )
    assert current_risk["status"] == "OPEN"


def test_corrupt_docx_returns_422_and_removes_file(client):
    login(client, "submitter")
    upload_root = client.app.state.settings.data_dir / "uploads"
    response = client.post(
        "/api/contracts",
        data={"title": "损坏文件", "contract_type_hint": "NDA"},
        files={
            "file": (
                "corrupt.docx",
                b"PK\x03\x04this-is-not-a-valid-office-package",
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert response.status_code == 422
    assert "损坏" in response.json()["detail"] or "无法读取" in response.json()["detail"]
    assert not list(upload_root.rglob("*.docx"))
    assert client.get("/api/contracts").json() == []


def test_upload_size_limit_is_checked_before_parsing(tmp_path):
    settings = Settings(
        seed_demo=False,
        database_url=f"sqlite:///{(tmp_path / 'limit.db').as_posix()}",
        data_dir=tmp_path / "data",
        task_mode="inline",
        max_upload_mb=1,
    )
    app = create_app(settings)
    with TestClient(app) as limited_client:
        login(limited_client, "submitter")
        response = limited_client.post(
            "/api/contracts",
            data={"title": "超大文件", "contract_type_hint": "NDA"},
            files={
                "file": (
                    "large.docx",
                    b"PK" + (b"\0" * (1024 * 1024)),
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                )
            },
        )
        assert response.status_code == 413
        assert "1 MB" in response.json()["detail"]
        assert not list((tmp_path / "data" / "uploads").rglob("*.docx"))


def test_whitespace_required_comments_and_risk_notes_are_rejected(client):
    login(client, "submitter")
    contract = upload(client)
    blank_submit = client.post(
        f"/api/contracts/{contract['id']}/submit",
        json={"comment": "   "},
    )
    assert blank_submit.status_code == 422
    submit = client.post(
        f"/api/contracts/{contract['id']}/submit",
        json={"comment": "请审阅"},
    )
    assert submit.status_code == 200
    login(client, "legal")
    blank_approval = client.post(
        f"/api/contracts/{contract['id']}/approvals",
        json={"decision": "APPROVED", "comment": "  "},
    )
    assert blank_approval.status_code == 422
    detail = client.get(f"/api/contracts/{contract['id']}").json()
    risk = detail["current_version"]["risks"][0]
    blank_risk_note = client.patch(
        f"/api/contracts/{contract['id']}/risks/{risk['id']}",
        json={"status": "ACCEPTED", "note": "   "},
    )
    assert blank_risk_note.status_code == 422


def test_long_single_paragraph_docx_uses_estimated_pages(client):
    login(client, "submitter")
    sentence = "本条款用于验证长段落合同的分页与页码定位，双方应遵守约定。"
    long_paragraph = (sentence * 400)[:8004]
    response = client.post(
        "/api/contracts",
        data={"title": "长段落 NDA", "contract_type_hint": "NDA"},
        files={
            "file": (
                "long-paragraph.docx",
                make_docx(long_paragraph),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert response.status_code == 201, response.text
    payload = response.json()
    assert payload["page_count"] >= 4
    assert max(item["page"] for item in payload["current_version"]["clauses"]) > 1


def test_failed_task_can_only_be_claimed_once_for_retry(client):
    login(client, "submitter")
    contract = upload(client)
    job_id = contract["processing_jobs"][0]["id"]
    with client.app.state.session_factory() as db:
        job = db.get(ProcessingJob, job_id)
        current_contract = db.get(Contract, contract["id"])
        job.status = "FAILED"
        job.error = "temporary failure"
        current_contract.processing_status = "FAILED"
        db.commit()
    first = client.post(
        f"/api/contracts/{contract['id']}/processing/{job_id}/retry"
    )
    assert first.status_code == 200, first.text
    second = client.post(
        f"/api/contracts/{contract['id']}/processing/{job_id}/retry"
    )
    assert second.status_code == 409


def test_stale_queued_task_is_reclaimed_once(client, monkeypatch):
    login(client, "submitter")
    contract = upload(client)
    job_id = contract["processing_jobs"][0]["id"]
    with client.app.state.session_factory() as db:
        job = db.get(ProcessingJob, job_id)
        current_contract = db.get(Contract, contract["id"])
        job.status = "QUEUED"
        job.started_at = datetime.now(timezone.utc) - timedelta(minutes=20)
        job.completed_at = None
        current_contract.processing_status = "QUEUED"
        db.commit()

    enqueued: list[str] = []
    monkeypatch.setattr(
        task_runner_module,
        "enqueue_processing_job",
        lambda claimed_id, _settings: enqueued.append(claimed_id) or "test",
    )
    settings = client.app.state.settings.model_copy(
        update={
            "task_requeue_enabled": True,
            "task_requeue_after_seconds": 600,
            "task_requeue_interval_seconds": 60,
        }
    )
    assert requeue_stale_processing_jobs(settings) == 1
    assert requeue_stale_processing_jobs(settings) == 0
    assert enqueued == [job_id]
    with client.app.state.session_factory() as db:
        assert db.get(ProcessingJob, job_id).status == "QUEUED"
        assert db.get(Contract, contract["id"]).processing_status == "QUEUED"


def test_enqueue_failure_marks_created_job_failed(client, monkeypatch):
    def fail_enqueue(_job_id, _settings):
        raise TaskEnqueueError("redis unavailable")

    monkeypatch.setattr(contracts_api_module, "enqueue_processing_job", fail_enqueue)
    login(client, "submitter")
    response = client.post(
        "/api/contracts",
        data={"title": "入队失败测试", "contract_type_hint": "NDA"},
        files={
            "file": (
                "nda.docx",
                make_docx(NDA_TEXT),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert response.status_code == 503
    with client.app.state.session_factory() as db:
        job = db.scalar(select(ProcessingJob))
        contract = db.scalar(select(Contract))
        assert job.status == "FAILED"
        assert "redis unavailable" in job.error
        assert contract.processing_status == "FAILED"


def test_pdf_page_limit_rejects_before_analysis(tmp_path):
    settings = Settings(
        seed_demo=False,
        database_url=f"sqlite:///{(tmp_path / 'page-limit.db').as_posix()}",
        data_dir=tmp_path / "data",
        task_mode="inline",
        max_document_pages=1,
    )
    app = create_app(settings)
    document = fitz.open()
    for page_no in range(2):
        page = document.new_page()
        page.insert_text(
            (72, 72),
            f"NDA agreement page {page_no + 1}. This confidential agreement is governed by law.",
            fontsize=11,
        )
    pdf_bytes = document.tobytes()
    document.close()
    with TestClient(app) as limited_client:
        login(limited_client, "submitter")
        response = limited_client.post(
            "/api/contracts",
            data={"title": "超页数 PDF", "contract_type_hint": "NDA"},
            files={"file": ("too-many-pages.pdf", BytesIO(pdf_bytes), "application/pdf")},
        )
        assert response.status_code == 422
        assert "页数超过" in response.json()["detail"]
        assert not list((tmp_path / "data" / "uploads").rglob("*.pdf"))


def test_ocr_page_limit_is_enforced(tmp_path, monkeypatch):
    ocr_calls = []

    def unexpected_ocr(*args, **kwargs):
        ocr_calls.append(1)
        raise AssertionError("OCR worker must not start when page limit is exceeded")

    monkeypatch.setattr(
        document_parser_module,
        "ocr_pdf_pages",
        unexpected_ocr,
    )
    settings = Settings(
        seed_demo=False,
        database_url=f"sqlite:///{(tmp_path / 'ocr-limit.db').as_posix()}",
        data_dir=tmp_path / "data",
        task_mode="inline",
        max_ocr_pages=1,
    )
    app = create_app(settings)
    document = fitz.open()
    for _ in range(5):
        document.new_page()
    pdf_bytes = document.tobytes()
    document.close()
    with TestClient(app) as limited_client:
        login(limited_client, "submitter")
        response = limited_client.post(
            "/api/contracts",
            data={"title": "超 OCR 页数", "contract_type_hint": "NDA"},
            files={"file": ("ocr-pages.pdf", BytesIO(pdf_bytes), "application/pdf")},
        )
        assert response.status_code == 422
        assert "OCR 的页数超过" in response.json()["detail"]
        assert len(ocr_calls) == 0


def test_ocr_pdf_batch_worker_is_hard_terminated_at_deadline(tmp_path):
    pdf_path = tmp_path / "blocking.pdf"
    document = fitz.open()
    document.new_page()
    document.save(pdf_path)
    document.close()
    started = time.monotonic()
    with pytest.raises(OcrTimeoutError):
        ocr_pdf_pages(
            pdf_path,
            [1],
            tmp_path / "ocr-output.json",
            0.15,
            test_delay_seconds=1.0,
        )
    elapsed = time.monotonic() - started
    assert elapsed < 0.8


def test_one_ocr_worker_handles_all_pages_in_a_document(tmp_path, monkeypatch):
    document = fitz.open()
    for _ in range(5):
        document.new_page()
    pdf_path = tmp_path / "five-pages.pdf"
    document.save(pdf_path)
    document.close()
    calls = []

    def fake_batch(path, page_numbers, output_path, timeout_seconds, **kwargs):
        calls.append(list(page_numbers))
        return {
            page_no: OcrResult(
                text="NDA AGREEMENT\nThis confidential agreement is governed by law.",
                confidence=0.9,
                line_count=2,
            )
            for page_no in page_numbers
        }

    monkeypatch.setattr(document_parser_module, "ocr_pdf_pages", fake_batch)
    pages, full_text, confidence, ocr_page_count, warnings = (
        document_parser_module._extract_pdf(
            pdf_path,
            max_pages=10,
            max_ocr_pages=10,
            ocr_timeout_seconds=5,
            deadline=time.monotonic() + 10,
            document_id="doc-test",
        )
    )
    assert calls == [[1, 2, 3, 4, 5]]
    assert ocr_page_count == 5
    assert confidence == 0.9
    assert not warnings
    assert all(page["ocr_applied"] for page in pages)


def test_ocr_worker_crash_releases_concurrency_slot(tmp_path):
    invalid_pdf = tmp_path / "invalid.pdf"
    invalid_pdf.write_bytes(b"not-a-pdf")
    for index in range(2):
        with pytest.raises(OcrError) as exc_info:
            ocr_pdf_pages(
                invalid_pdf,
                [1],
                tmp_path / f"failed-{index}.json",
                1.0,
            )
        assert not isinstance(exc_info.value, OcrTimeoutError)


def test_ocr_worker_concurrency_limit_serializes_documents(tmp_path):
    configure_ocr_concurrency(1)
    invalid_pdf = tmp_path / "invalid.pdf"
    invalid_pdf.write_bytes(b"not-a-pdf")

    def run(index):
        with pytest.raises(OcrError):
            ocr_pdf_pages(
                invalid_pdf,
                [1],
                tmp_path / f"queued-{index}.json",
                3.0,
                test_delay_seconds=0.3,
            )

    started = time.monotonic()
    with ThreadPoolExecutor(max_workers=2) as executor:
        list(executor.map(run, [1, 2]))
    elapsed = time.monotonic() - started
    assert 0.55 <= elapsed < 2.5


def test_docx_uncompressed_size_limit(tmp_path):
    settings = Settings(
        seed_demo=False,
        database_url=f"sqlite:///{(tmp_path / 'docx-limit.db').as_posix()}",
        data_dir=tmp_path / "data",
        task_mode="inline",
        max_docx_uncompressed_mb=1,
    )
    app = create_app(settings)
    with TestClient(app) as limited_client:
        login(limited_client, "submitter")
        response = limited_client.post(
            "/api/contracts",
            data={"title": "高压缩 DOCX", "contract_type_hint": "NDA"},
            files={
                "file": (
                    "compressed.docx",
                    make_docx("NDA " + ("A" * 1_300_000)),
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                )
            },
        )
        assert response.status_code == 422
        assert "解压后体积超过" in response.json()["detail"]


def test_inline_task_timeout_recovers_failed_upload(tmp_path, monkeypatch):
    original_analyze = contract_service_module.ReviewAgent.analyze

    def slow_analyze(self, *args, **kwargs):
        time.sleep(0.05)
        return original_analyze(self, *args, **kwargs)

    monkeypatch.setattr(contract_service_module.ReviewAgent, "analyze", slow_analyze)
    settings = Settings(
        seed_demo=False,
        database_url=f"sqlite:///{(tmp_path / 'timeout.db').as_posix()}",
        data_dir=tmp_path / "data",
        task_mode="inline",
        task_timeout_seconds=0.01,
    )
    app = create_app(settings)
    with TestClient(app) as limited_client:
        login(limited_client, "submitter")
        response = limited_client.post(
            "/api/contracts",
            data={"title": "超时合同", "contract_type_hint": "NDA"},
            files={
                "file": (
                    "timeout.docx",
                    make_docx(NDA_TEXT),
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                )
            },
        )
        assert response.status_code == 422
        assert "超时" in response.json()["detail"]
        assert limited_client.get("/api/contracts").json() == []


def test_scanned_pdf_is_processed_with_ocr(client):
    source = fitz.open()
    source_page = source.new_page()
    source_page.insert_text(
        (72, 72),
        "NDA AGREEMENT\nThis confidential agreement is governed by the laws of China.",
        fontsize=20,
    )
    pixmap = source_page.get_pixmap(matrix=fitz.Matrix(2, 2))
    image_bytes = pixmap.tobytes("png")
    scanned = fitz.open()
    scanned_page = scanned.new_page(width=source_page.rect.width, height=source_page.rect.height)
    scanned_page.insert_image(scanned_page.rect, stream=image_bytes)
    scanned_bytes = scanned.tobytes()
    source.close()
    scanned.close()

    login(client, "submitter")
    response = client.post(
        "/api/contracts",
        data={"title": "扫描 NDA", "contract_type_hint": "NDA"},
        files={"file": ("scanned.pdf", BytesIO(scanned_bytes), "application/pdf")},
    )
    assert response.status_code == 201, response.text
    payload = response.json()["current_version"]
    assert payload["parse_mode"] == "PDF_OCR"
    assert payload["ocr_page_count"] == 1
    assert payload["ocr_confidence"] and payload["ocr_confidence"] > 0.5
