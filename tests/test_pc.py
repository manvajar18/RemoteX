import pytest
from fastapi.testclient import TestClient

from main import app
from monitor import compute_alerts

client = TestClient(app)
MASTER = {"Authorization": "Bearer test-token-123"}
LIMITS = {"cpu": 90, "ram": 90, "disk": 90, "battery": 20}


def pair_device():
    code = client.post("/pairing/code", headers=MASTER).json()["code"]
    r = client.post("/pair", json={"code": code, "device_name": "Test phone"})
    assert r.status_code == 200
    return r.json()


def snap(cpu=10, ram=10, disk=10, battery=None):
    return {
        "cpu": {"percent": cpu},
        "memory": {"percent": ram},
        "disks": [{"mountpoint": "C:\\", "percent": disk}],
        "battery": battery,
    }


@pytest.mark.parametrize("path", ["/pc/overview", "/pc/network", "/pc/processes", "/pc/alerts"])
def test_pc_endpoints_require_token(path):
    assert client.get(path).status_code == 401


def test_overview_shape():
    r = client.get("/pc/overview", headers=MASTER)
    assert r.status_code == 200
    data = r.json()
    for key in ("system", "cpu", "memory", "disks", "battery", "temperature_c",
                "uptime_seconds", "process_count", "alerts"):
        assert key in data
    assert 0 <= data["cpu"]["percent"] <= 100
    assert 0 <= data["memory"]["percent"] <= 100
    assert data["uptime_seconds"] > 0
    assert isinstance(data["alerts"], list)


def test_network_speeds_are_numbers():
    first = client.get("/pc/network", headers=MASTER).json()
    assert "speeds_ready" in first
    second = client.get("/pc/network", headers=MASTER).json()
    assert second["speeds_ready"] is True
    for key in ("up_bytes_per_s", "down_bytes_per_s", "total_sent_mb", "total_received_mb"):
        assert second[key] >= 0


def test_processes_default():
    r = client.get("/pc/processes", headers=MASTER)
    assert r.status_code == 200
    rows = r.json()["processes"]
    assert 1 <= len(rows) <= 10
    assert all(row["pid"] != 0 for row in rows)


def test_processes_sort_and_limit():
    r = client.get("/pc/processes?sort=memory&limit=3", headers=MASTER)
    assert r.status_code == 200
    rows = r.json()["processes"]
    assert len(rows) == 3
    mems = [row["memory_mb"] for row in rows]
    assert mems == sorted(mems, reverse=True)


def test_processes_reject_bad_params():
    assert client.get("/pc/processes?sort=evil", headers=MASTER).status_code == 422
    assert client.get("/pc/processes?limit=0", headers=MASTER).status_code == 422
    assert client.get("/pc/processes?limit=100", headers=MASTER).status_code == 422


def test_processes_expose_no_command_lines():
    rows = client.get("/pc/processes", headers=MASTER).json()["processes"]
    for row in rows:
        assert set(row) == {"pid", "name", "cpu_percent", "memory_mb"}


def test_device_token_can_read():
    device = pair_device()
    h = {"Authorization": f"Bearer {device['device_token']}"}
    assert client.get("/pc/overview", headers=h).status_code == 200


def test_no_alerts_when_healthy():
    assert compute_alerts(snap(), LIMITS) == []


def test_cpu_alert():
    alerts = compute_alerts(snap(cpu=95), LIMITS)
    assert [a["kind"] for a in alerts] == ["cpu"]
    assert alerts[0]["level"] == "warning"


def test_disk_alert():
    alerts = compute_alerts(snap(disk=92), LIMITS)
    assert alerts[0]["kind"] == "disk" and "C:" in alerts[0]["message"]


def test_battery_alert_only_when_unplugged():
    low_unplugged = snap(battery={"percent": 15, "plugged": False})
    low_charging = snap(battery={"percent": 15, "plugged": True})
    assert [a["kind"] for a in compute_alerts(low_unplugged, LIMITS)] == ["battery"]
    assert compute_alerts(low_charging, LIMITS) == []


def test_critical_level():
    alerts = compute_alerts(snap(cpu=99, battery={"percent": 8, "plugged": False}), LIMITS)
    assert {a["kind"]: a["level"] for a in alerts} == {"cpu": "critical", "battery": "critical"}