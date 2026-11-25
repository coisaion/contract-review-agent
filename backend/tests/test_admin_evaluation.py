from __future__ import annotations


def test_admin_permissions_and_rule_update(client, admin_headers, legal_headers):
    rules = client.get("/api/rules", headers=admin_headers).json()
    rule = next(item for item in rules if item["code"] == "PROC-PAYMENT")

    forbidden = client.patch(
        f"/api/admin/rules/{rule['id']}",
        headers=legal_headers,
        json={"severity": "HIGH"},
    )
    assert forbidden.status_code == 403

    updated = client.patch(
        f"/api/admin/rules/{rule['id']}",
        headers=admin_headers,
        json={"severity": "HIGH", "sort_order": 125},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["severity"] == "HIGH"

    audit = client.get("/api/audit-events", headers=admin_headers)
    assert audit.status_code == 200
    assert any(item["action"] == "RULE_UPDATED" for item in audit.json())

    audit_forbidden = client.get("/api/audit-events", headers=legal_headers)
    assert audit_forbidden.status_code == 403


def test_offline_evaluation_regression(client, admin_headers):
    response = client.post(
        "/api/evaluations/run",
        headers=admin_headers,
        json={"dataset": "baseline.json"},
    )
    assert response.status_code == 201, response.text
    payload = response.json()
    assert payload["status"] == "PASS"
    assert payload["metrics"]["case_count"] == 4
    assert payload["metrics"]["field_accuracy"] >= 0.9
    assert payload["metrics"]["finding_f1"] >= 0.9

    latest = client.get("/api/evaluations/latest", headers=admin_headers)
    assert latest.status_code == 200
    assert latest.json()["id"] == payload["id"]


def test_demo_seed_is_browsable(demo_client, admin_headers):
    contracts = demo_client.get("/api/contracts", headers=admin_headers)
    assert contracts.status_code == 200
    payload = contracts.json()
    assert len(payload) == 3
    assert {item["contract_type"] for item in payload} == {"NDA", "PROCUREMENT", "SERVICE"}
    assert any(item["version_count"] == 2 for item in payload)
