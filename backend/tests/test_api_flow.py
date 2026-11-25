from __future__ import annotations

from io import BytesIO

import fitz

from tests.conftest import make_docx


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

NDA_REVISED = """
双向保密协议
甲方：上海启明科技有限公司
乙方：北京远山数据有限公司
第一条 保密信息
保密信息指双方在合作中披露并标注为保密的技术和经营信息，包括技术资料和报价。
第二条 保密期限
保密期限为三年。
第三条 例外与返还
已公开、已合法持有或独立开发的信息不属于保密信息。合同终止后应返还或销毁资料。
第四条 人员与救济
可向确有必要的员工和顾问披露，并施加同等保密义务。违约方应承担损失赔偿，另一方可申请禁令。
第五条 责任上限与法律
累计赔偿责任不超过合同总金额。本协议适用中华人民共和国法律。
"""


def upload(client, headers, text=NDA_TEXT, filename="nda.docx"):
    response = client.post(
        "/api/contracts",
        headers=headers,
        data={"title": "测试保密协议", "contract_type_hint": "NDA"},
        files={
            "file": (
                filename,
                make_docx(text),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_health_users_and_rules(client, admin_headers):
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    users = client.get("/api/users", headers=admin_headers)
    assert users.status_code == 200
    assert {item["role"] for item in users.json()} == {"submitter", "legal", "admin"}

    rules = client.get("/api/rules", headers=admin_headers)
    assert rules.status_code == 200
    assert 20 <= len(rules.json()) <= 30


def test_upload_submit_and_approve(client, submitter_headers, legal_headers):
    contract = upload(client, submitter_headers)
    assert contract["status"] == "DRAFT"
    assert contract["contract_type"] == "NDA"
    assert contract["current_version"]["risk_score"] > 0
    assert any(
        item["rule_code"] == "NDA-TERM"
        for item in contract["current_version"]["risks"]
    )

    pending = client.post(
        f"/api/contracts/{contract['id']}/submit",
        headers=submitter_headers,
        json={"comment": "请法务审阅十年保密期限。"},
    )
    assert pending.status_code == 200, pending.text
    assert pending.json()["status"] == "PENDING_REVIEW"

    forbidden = client.post(
        f"/api/contracts/{contract['id']}/approvals",
        headers=submitter_headers,
        json={"decision": "APPROVED", "comment": "自行批准"},
    )
    assert forbidden.status_code == 403

    approved = client.post(
        f"/api/contracts/{contract['id']}/approvals",
        headers=legal_headers,
        json={"decision": "APPROVED", "comment": "条款已确认，同意签署。"},
    )
    assert approved.status_code == 201, approved.text
    payload = approved.json()
    assert payload["status"] == "APPROVED"
    assert payload["approvals"][0]["decision"] == "APPROVED"
    assert any(item["action"] == "APPROVAL_APPROVED" for item in payload["audit_events"])


def test_revision_comparison_and_risk_workflow(client, submitter_headers, legal_headers):
    contract = upload(client, submitter_headers)
    second = client.post(
        f"/api/contracts/{contract['id']}/versions",
        headers=submitter_headers,
        data={"contract_type_hint": "NDA"},
        files={
            "file": (
                "nda-v2.docx",
                make_docx(NDA_REVISED),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert second.status_code == 200, second.text
    payload = second.json()
    assert payload["latest_version_no"] == 2
    assert payload["status"] == "DRAFT"

    comparison = client.get(
        f"/api/contracts/{contract['id']}/versions/2/comparison",
        headers=submitter_headers,
    )
    assert comparison.status_code == 200
    comparison_payload = comparison.json()
    changed_keys = {item["key"] for item in comparison_payload["fields"]}
    assert "confidentiality_term" in changed_keys
    assert comparison_payload["summary"]["clause_modified"] >= 1
    assert comparison_payload["summary"]["risk_resolved"] >= 1

    current_risk = payload["current_version"]["risks"][0]
    updated = client.patch(
        f"/api/contracts/{contract['id']}/risks/{current_risk['id']}",
        headers=legal_headers,
        json={"status": "ACCEPTED", "note": "已由业务负责人确认。"},
    )
    assert updated.status_code == 200, updated.text
    risk = next(
        item
        for item in updated.json()["current_version"]["risks"]
        if item["id"] == current_risk["id"]
    )
    assert risk["status"] == "ACCEPTED"


def test_legal_cannot_upload_and_validation_errors(client, legal_headers):
    response = client.post(
        "/api/contracts",
        headers=legal_headers,
        data={"title": "无权限上传", "contract_type_hint": "NDA"},
        files={"file": ("nda.docx", make_docx(NDA_TEXT), "application/octet-stream")},
    )
    assert response.status_code == 403

    invalid_type = client.post(
        "/api/contracts",
        headers={"X-User-Id": "user-submitter"},
        data={"title": "错误类型", "contract_type_hint": "LEASE"},
        files={"file": ("nda.docx", make_docx(NDA_TEXT), "application/octet-stream")},
    )
    assert invalid_type.status_code == 422


def test_pdf_text_upload(client, submitter_headers):
    document = fitz.open()
    page = document.new_page()
    page.insert_text(
        (72, 72),
        "SERVICE AGREEMENT\nParty A: Shanghai Qiming\nParty B: Beijing Yuanshan\n"
        "The parties agree that this service agreement is governed by the laws of "
        "the People's Republic of China. The service fee is payable within 30 days.",
        fontsize=11,
    )
    pdf_bytes = document.tobytes()
    document.close()

    response = client.post(
        "/api/contracts",
        headers=submitter_headers,
        data={"title": "PDF 服务合同", "contract_type_hint": "SERVICE"},
        files={"file": ("service.pdf", BytesIO(pdf_bytes), "application/pdf")},
    )
    assert response.status_code == 201, response.text
    payload = response.json()
    assert payload["current_version"]["parse_mode"] == "PDF_TEXT"
    assert payload["page_count"] == 1
    assert payload["contract_type"] == "SERVICE"
