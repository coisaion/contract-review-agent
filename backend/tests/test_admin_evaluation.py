from __future__ import annotations

from tests.conftest import login, make_docx
from pathlib import Path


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


def test_rule_set_draft_simulation_and_publish(client):
    login(client, "submitter")
    upload = client.post(
        "/api/contracts",
        data={"title": "规则模拟样例", "contract_type_hint": "NDA"},
        files={
            "file": (
                "nda.docx",
                make_docx(NDA_TEXT),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert upload.status_code == 201
    login(client, "admin")
    rule_sets = client.get("/api/rule-sets")
    assert rule_sets.status_code == 200
    nda_set = next(item for item in rule_sets.json() if item["contract_type"] == "NDA")
    draft = client.post(
        "/api/rule-sets/NDA/drafts",
        json={
            "base_version_id": nda_set["published_version_id"],
            "name": "NDA 高敏规则测试",
            "notes": "测试规则集版本化",
        },
    )
    assert draft.status_code == 201, draft.text
    version_id = draft.json()["id"]
    rules = draft.json()["rules"]
    term_rule = next(item for item in rules if item["code"] == "NDA-TERM")
    term_rule["severity"] = "MEDIUM"
    assert client.patch(
        f"/api/rule-sets/versions/{version_id}",
        json={"rules": rules},
    ).status_code == 200
    simulation = client.post(
        f"/api/rule-sets/versions/{version_id}/simulate",
        json={"contract_ids": []},
    )
    assert simulation.status_code == 200, simulation.text
    assert simulation.json()["summary"]["contracts_checked"] >= 1
    published = client.post(
        f"/api/rule-sets/versions/{version_id}/publish",
        json={"notes": "模拟通过并发布"},
    )
    assert published.status_code == 200, published.text
    assert published.json()["status"] == "PUBLISHED"


def test_offline_evaluation_uses_published_rule_sets(demo_client):
    login(demo_client, "admin")
    rule_sets = demo_client.get("/api/rule-sets").json()
    nda_set = next(item for item in rule_sets if item["contract_type"] == "NDA")
    draft = demo_client.post(
        "/api/rule-sets/NDA/drafts",
        json={
            "base_version_id": nda_set["published_version_id"],
            "name": "评测口径单规则",
            "notes": "",
        },
    )
    assert draft.status_code == 201, draft.text
    version_id = draft.json()["id"]
    one_rule = next(item for item in draft.json()["rules"] if item["code"] == "NDA-TERM")
    assert demo_client.patch(
        f"/api/rule-sets/versions/{version_id}",
        json={"rules": [one_rule]},
    ).status_code == 200
    assert demo_client.post(
        f"/api/rule-sets/versions/{version_id}/simulate",
        json={"contract_ids": []},
    ).status_code == 200
    assert demo_client.post(
        f"/api/rule-sets/versions/{version_id}/publish",
        json={"notes": ""},
    ).status_code == 200

    evaluation = demo_client.post(
        "/api/evaluations/run",
        json={"dataset": "baseline.json"},
    )
    assert evaluation.status_code == 201, evaluation.text
    payload = evaluation.json()
    assert payload["status"] == "FAIL"
    assert payload["metrics"]["rule_set_versions"]["NDA"]["id"] == version_id
    nda_results = [
        item
        for item in payload["results"]
        if item["contract_type_actual"] == "NDA"
    ]
    assert nda_results
    assert {
        code for item in nda_results for code in item["actual_risk_codes"]
    } <= {"NDA-TERM"}


def test_offline_evaluation_200_cases(client):
    login(client, "admin")
    response = client.post(
        "/api/evaluations/run",
        json={"dataset": "pilot-redacted-200.json"},
    )
    assert response.status_code == 201, response.text
    payload = response.json()
    assert payload["status"] == "PASS"
    assert payload["metrics"]["case_count"] == 201
    assert payload["metrics"]["field_accuracy"] >= 0.9
    assert payload["metrics"]["finding_f1"] >= 0.9


def test_audit_permissions(client):
    login(client, "legal")
    assert client.get("/api/audit-events").status_code == 403
    login(client, "legal_lead")
    assert client.get("/api/audit-events").status_code == 200


def test_invalid_rule_snapshot_and_empty_simulation_are_rejected(client):
    login(client, "admin")
    invalid_draft = client.post(
        "/api/rule-sets/NDA/drafts",
        json={
            "name": "非法草稿",
            "notes": "不应创建",
            "rules": [{"foo": "bar"}],
        },
    )
    assert invalid_draft.status_code == 422
    rule_sets = client.get("/api/rule-sets").json()
    nda_set = next(item for item in rule_sets if item["contract_type"] == "NDA")
    draft = client.post(
        "/api/rule-sets/NDA/drafts",
        json={
            "base_version_id": nda_set["published_version_id"],
            "name": "无历史合同模拟",
            "notes": "",
        },
    )
    assert draft.status_code == 201
    version_id = draft.json()["id"]
    simulation = client.post(
        f"/api/rule-sets/versions/{version_id}/simulate",
        json={"contract_ids": []},
    )
    assert simulation.status_code == 409
    publish = client.post(
        f"/api/rule-sets/versions/{version_id}/publish",
        json={"notes": ""},
    )
    assert publish.status_code == 409


def test_null_rule_set_updates_are_rejected(client):
    login(client, "admin")
    rule_sets = client.get("/api/rule-sets").json()
    nda_set = next(item for item in rule_sets if item["contract_type"] == "NDA")
    draft = client.post(
        "/api/rule-sets/NDA/drafts",
        json={
            "base_version_id": nda_set["published_version_id"],
            "name": "Null 测试",
            "notes": "",
        },
    )
    assert draft.status_code == 201
    update = client.patch(
        f"/api/rule-sets/versions/{draft.json()['id']}",
        json={"notes": None},
    )
    assert update.status_code == 422


def test_rule_set_requires_active_rule_and_object_config(client):
    login(client, "admin")
    rule_sets = client.get("/api/rule-sets").json()
    nda_set = next(item for item in rule_sets if item["contract_type"] == "NDA")
    base = client.post(
        "/api/rule-sets/NDA/drafts",
        json={
            "base_version_id": nda_set["published_version_id"],
            "name": "基础规则快照",
            "notes": "",
        },
    )
    assert base.status_code == 201
    rules = base.json()["rules"]
    disabled = [dict(rule, active=False) for rule in rules]
    all_disabled = client.post(
        "/api/rule-sets/NDA/drafts",
        json={
            "name": "全部停用",
            "notes": "",
            "rules": disabled,
        },
    )
    assert all_disabled.status_code == 422
    for invalid_config in ([], "not-an-object", 123):
        invalid_rules = [dict(rule) for rule in rules]
        invalid_rules[0]["config"] = invalid_config
        response = client.post(
            "/api/rule-sets/NDA/drafts",
            json={
                "name": "非法 config",
                "notes": "",
                "rules": invalid_rules,
            },
        )
        assert response.status_code == 422, (invalid_config, response.text)


def test_demo_seed_has_v2_workflow(demo_client):
    login(demo_client, "admin")
    contracts = demo_client.get("/api/contracts").json()
    assert len(contracts) == 3
    assert any(item["version_count"] == 2 for item in contracts)
    assert any(item["approval_round"] >= 1 for item in contracts)
    rule_sets = demo_client.get("/api/rule-sets")
    assert rule_sets.status_code == 200
    assert len(rule_sets.json()) == 3


def test_backend_image_contains_migration_files():
    dockerfile = (Path(__file__).resolve().parents[1] / "Dockerfile").read_text(
        encoding="utf-8"
    )
    assert "COPY alembic.ini" in dockerfile
    assert "COPY migrations" in dockerfile
