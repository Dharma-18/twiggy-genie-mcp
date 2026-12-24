"""Tests use their own database: a temp SQLite file, or TEST_DATABASE_URL if set."""

import os
import tempfile
from pathlib import Path

worker = os.getenv("PYTEST_XDIST_WORKER", "main")
folder = tempfile.mkdtemp(prefix=f"twiggy-{worker}-")
os.environ["DATABASE_URL"] = os.getenv("TEST_DATABASE_URL") or f"sqlite:///{(Path(folder) / 'test.db').as_posix()}"
os.environ["JWT_SECRET"] = "test-secret-that-is-long-enough-for-hs256"
os.environ["APP_ENV"] = "test"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402


class Agent:
    """One user, talking to the server the way an AI assistant does."""

    def __init__(self, client, **profile):
        self.client = client
        body = {"diet": "nonveg", "allergens": [], "city": "Bengaluru", "budget": 1500} | profile
        response = client.post("/api/eval/token", json=body)
        assert response.status_code == 200, response.text
        self.headers = {"Authorization": f"Bearer {response.json()['token']}"}

    def rpc(self, method, params):
        headers = self.headers | {"Accept": "application/json, text/event-stream"}
        response = self.client.post("/mcp", headers=headers, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
        assert response.status_code == 200, response.text
        return response.json()["result"]

    def call(self, tool, **arguments):
        """Successful tool call: returns the structured output."""
        result = self.rpc("tools/call", {"name": tool, "arguments": arguments})
        assert not result.get("isError"), result
        return result["structuredContent"]

    def refused(self, tool, **arguments) -> str:
        """Tool call that must fail: returns the error text."""
        result = self.rpc("tools/call", {"name": tool, "arguments": arguments})
        assert result.get("isError"), result
        return result["content"][0]["text"]


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def agent(client):
    return lambda **profile: Agent(client, **profile)


@pytest.fixture
def db():
    with SessionLocal() as session:
        yield session
