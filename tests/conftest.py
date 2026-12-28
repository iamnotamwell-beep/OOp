import pytest
from fastapi.testclient import TestClient
from backend.main import create_app

@pytest.fixture
def client(tmp_path):
    app = create_app(tmp_path / "test.sqlite3", tmp_path / "uploads")
    with TestClient(app) as test_client:
        yield test_client
