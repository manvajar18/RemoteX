from fastapi.testclient import TestClient

from main import app

client = TestClient(app)
MASTER = {"Authorization": "Bearer test-token-123"}


def new_code():
    r = client.post("/pairing/code", headers=MASTER)
    assert r.status_code == 200
    return r.json()["code"]


def pair_device(name="Test phone"):
    code = new_code()
    r = client.post("/pair", json={"code": code, "device_name": name})
    assert r.status_code == 200
    return r.json()


def test_create_code_requires_master_token():
    assert client.post("/pairing/code").status_code == 401


def test_paired_device_token_works():
    data = pair_device()
    h = {"Authorization": f"Bearer {data['device_token']}"}
    assert client.get("/secure", headers=h).status_code == 200
    assert client.get("/system/stats", headers=h).status_code == 200


def test_code_is_single_use():
    code = new_code()
    ok = client.post("/pair", json={"code": code, "device_name": "A"})
    again = client.post("/pair", json={"code": code, "device_name": "B"})
    assert ok.status_code == 200
    assert again.status_code == 400


def test_wrong_code_rejected():
    code = new_code()
    wrong = "000000" if code != "000000" else "111111"
    r = client.post("/pair", json={"code": wrong, "device_name": "X"})
    assert r.status_code == 401


def test_too_many_wrong_attempts_cancel_the_code():
    code = new_code()
    wrong = "000000" if code != "000000" else "111111"
    last = None
    for _ in range(5):
        last = client.post("/pair", json={"code": wrong, "device_name": "X"})
    assert last.status_code == 429
    good = client.post("/pair", json={"code": code, "device_name": "X"})
    assert good.status_code == 400


def test_revoked_device_is_rejected():
    data = pair_device()
    h = {"Authorization": f"Bearer {data['device_token']}"}
    assert client.get("/secure", headers=h).status_code == 200
    r = client.delete(f"/devices/{data['device_id']}", headers=MASTER)
    assert r.status_code == 200
    assert client.get("/secure", headers=h).status_code == 401


def test_device_token_cannot_use_admin_endpoints():
    data = pair_device()
    h = {"Authorization": f"Bearer {data['device_token']}"}
    assert client.get("/devices", headers=h).status_code == 401
    assert client.post("/pairing/code", headers=h).status_code == 401


def test_device_list_never_exposes_tokens():
    pair_device()
    r = client.get("/devices", headers=MASTER)
    assert r.status_code == 200
    for d in r.json():
        assert "token_hash" not in d
        assert "device_token" not in d