import os

os.environ["REMOTEX_ACCESS_TOKEN"] = "test-token-123"

from fastapi.testclient import TestClient
from main import app

client = TestClient(app)
GOOD = {"Authorization": "Bearer test-token-123"}
BAD = {"Authorization": "Bearer wrong"}


def test_health_is_public():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "online"


def test_secure_without_token():
    assert client.get("/secure").status_code == 401


def test_secure_wrong_token():
    assert client.get("/secure", headers=BAD).status_code == 401


def test_secure_valid_token():
    r = client.get("/secure", headers=GOOD)
    assert r.status_code == 200
    assert r.json()["status"] == "authenticated"


def test_system_stats_requires_token():
    assert client.get("/system/stats").status_code == 401


def test_system_stats_valid():
    r = client.get("/system/stats", headers=GOOD)
    assert r.status_code == 200
    assert "cpu_percent" in r.json()