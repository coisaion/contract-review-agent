from __future__ import annotations

from io import BytesIO

import pytest
from docx import Document
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def make_docx(text: str) -> bytes:
    document = Document()
    for line in text.strip().splitlines():
        document.add_paragraph(line)
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()


@pytest.fixture
def client(tmp_path):
    settings = Settings(
        seed_demo=False,
        database_url=f"sqlite:///{(tmp_path / 'test.db').as_posix()}",
        data_dir=tmp_path / "data",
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
    )
    app = create_app(settings)
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def submitter_headers():
    return {"X-User-Id": "user-submitter"}


@pytest.fixture
def legal_headers():
    return {"X-User-Id": "user-legal"}


@pytest.fixture
def admin_headers():
    return {"X-User-Id": "user-admin"}
