"""
Regression: ISSUE-001 — GET / returned 404 (Not Found) instead of redirecting to /docs.
Found by /qa on 2026-05-29
Report: .gstack/qa-reports/qa-report-localhost-8000-2026-05-29.md
"""

import os

import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("ANTHROPIC_API_KEY", "test-key")
os.environ.setdefault("OPENAI_API_KEY", "test-openai-key")

from src.api.main import app  # noqa: E402 — env must be set first

CLIENT = TestClient(app, follow_redirects=False)


def test_root_redirects_to_docs():
    resp = CLIENT.get("/")
    assert resp.status_code in (307, 308)
    assert resp.headers["location"] == "/docs"


def test_root_does_not_404():
    client_following = TestClient(app, follow_redirects=True)
    resp = client_following.get("/")
    assert resp.status_code == 200
