import os
import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("DEMO_MODE", "true")
os.environ.setdefault("SECRET_KEY", "test-secret-key-for-vistaro-pytest")

from app.main import app


@pytest.fixture(scope="session")
def client() -> TestClient:
    return TestClient(app)
