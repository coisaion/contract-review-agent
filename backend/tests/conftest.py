from __future__ import annotations

from io import BytesIO

import pytest
from docx import Document
from fastapi.testclient import TestClient

from app.config import Settings
from app.auth.service import CSRF_COOKIE
from app.main import create_app


EMAILS = {
    "submitter": "submitter@example.local",
    "legal": "legal@example.local",
    "legal_lead": "lead@example.local",
    "finance": "finance@example.local",
    "admin": "admin@example.local",
}
PASSWORD = "Demo123!"


def make_docx(text: str) -> bytes:
    document = Document()
    for line in text.strip().splitlines():
        document.add_paragraph(line)
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def login(client: TestClient, role: str = "submitter") -> dict:
    response = client.post(
        "/api/auth/login",
        json={"email": EMAILS[role], "password": PASSWORD},
    )
    assert response.status_code == 200, response.text
    csrf_token = client.cookies.get(CSRF_COOKIE)
    assert csrf_token
    client.headers["X-CSRF-Token"] = csrf_token
    return response.json()["user"]


@pytest.fixture
def client(tmp_path):
    settings = Settings(
        seed_demo=False,
        database_url=f"sqlite:///{(tmp_path / 'test.db').as_posix()}",
        data_dir=tmp_path / "data",
        task_mode="inline",
        ocr_enabled=True,
        approval_scheduler_enabled=False,
        task_requeue_enabled=False,
    )
    app = create_app(settings)
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def demo_client(tmp_path):
    settings = Settings(
        seed_demo=True,
        database_url=f"sqlite:///{(tmp_path / 'demo.db').as_posix()}",
        data_dir=tmp_path / "data",
        task_mode="inline",
        approval_scheduler_enabled=False,
        task_requeue_enabled=False,
    )
    app = create_app(settings)
    with TestClient(app) as test_client:
        yield test_client
