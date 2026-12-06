import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

import actions
from main import app
from routers import control

client = TestClient(app)
MASTER_TOKEN = "test-token-123"
MASTER = {"Authorization": f"Bearer {MASTER_TOKEN}"}


class FakeGui:
    """Stands in for pyautogui, so the tests never touch your real mouse."""

    def __init__(self):
        self.calls = []

    def moveRel(self, x, y, **kw):
        self.calls.append(("moveRel", x, y))

    def click(self, **kw):
        self.calls.append(("click", kw["button"], kw["clicks"]))

    def scroll(self, amount, **kw):
        self.calls.append(("scroll", amount))

    def write(self, text, **kw):
        self.calls.append(("write", text))

    def press(self, key, **kw):
        self.calls.append(("press", key))


@pytest.fixture
def gui(monkeypatch):
    fake = FakeGui()
    monkeypatch.setattr(actions, "_gui", lambda: fake)
    return fake


def pair_device():
    code = client.post("/pairing/code", headers=MASTER).json()["code"]
    r = client.post("/pair", json={"code": code, "device_name": "Test phone"})
    assert r.status_code == 200
    return r.json()


def auth(ws, token):
    ws.send_json({"type": "auth", "token": token})
    return ws.receive_json()


def test_ws_rejects_missing_auth(gui):
    with client.websocket_connect("/ws/input") as ws:
        ws.send_json({"type": "move", "dx": 5, "dy": 5})
        with pytest.raises(WebSocketDisconnect):
            ws.receive_json()
    assert gui.calls == []


def test_ws_rejects_wrong_token(gui):
    with client.websocket_connect("/ws/input") as ws:
        ws.send_json({"type": "auth", "token": "wrong-token"})
        with pytest.raises(WebSocketDisconnect):
            ws.receive_json()
    assert gui.calls == []


def test_ws_device_token_runs_actions(gui):
    device = pair_device()
    with client.websocket_connect("/ws/input") as ws:
        assert auth(ws, device["device_token"]) == {"type": "auth_ok"}
        ws.send_json({"type": "move", "dx": 5, "dy": -3})
        ws.send_json({"type": "click", "button": "right"})
        ws.send_json({"type": "scroll", "dy": -2})
        ws.send_json({"type": "type", "text": "hi"})
        ws.send_json({"type": "key", "key": "enter"})
        ws.send_json({"type": "ping"})
        assert ws.receive_json() == {"type": "pong"}
    assert gui.calls == [
        ("moveRel", 5, -3),
        ("click", "right", 1),
        ("scroll", -80),
        ("write", "hi"),
        ("press", "enter"),
    ]


def test_ws_bad_messages_get_errors(gui):
    with client.websocket_connect("/ws/input") as ws:
        auth(ws, MASTER_TOKEN)
        ws.send_json({"type": "move", "dx": "abc", "dy": 1})
        assert ws.receive_json()["detail"] == "bad arguments"
        ws.send_json({"type": "explode"})
        assert ws.receive_json()["detail"] == "unknown type"
        ws.send_json({"type": "key", "key": "alt"})
        assert ws.receive_json()["detail"] == "bad arguments"
        ws.send_text("not json")
        assert ws.receive_json()["detail"] == "bad message"
        ws.send_json([1, 2, 3])
        assert ws.receive_json()["detail"] == "bad message"
    assert gui.calls == []


def test_ws_revoked_device_is_disconnected(gui, monkeypatch):
    monkeypatch.setattr(control, "RECHECK_SECONDS", 0)
    device = pair_device()
    with client.websocket_connect("/ws/input") as ws:
        assert auth(ws, device["device_token"]) == {"type": "auth_ok"}
        r = client.delete(f"/devices/{device['device_id']}", headers=MASTER)
        assert r.status_code == 200
        ws.send_json({"type": "move", "dx": 1, "dy": 1})
        with pytest.raises(WebSocketDisconnect):
            ws.receive_json()
    assert gui.calls == []


def test_kill_switch_blocks_input(gui):
    assert client.post("/input/disable", headers=MASTER).status_code == 200
    try:
        with client.websocket_connect("/ws/input") as ws:
            auth(ws, MASTER_TOKEN)
            ws.send_json({"type": "move", "dx": 1, "dy": 1})
            assert ws.receive_json()["detail"] == "input disabled"
    finally:
        client.post("/input/enable", headers=MASTER)
    assert gui.calls == []


def test_kill_switch_is_admin_only(gui):
    device = pair_device()
    h = {"Authorization": f"Bearer {device['device_token']}"}
    assert client.post("/input/disable", headers=h).status_code == 401
    assert client.post("/input/disable").status_code == 401
    assert client.get("/input/status", headers=MASTER).json() == {"input_enabled": True}


def test_move_is_clamped(gui):
    actions.move(10_000, -10_000)
    assert gui.calls == [("moveRel", 200, -200)]


def test_only_whitelisted_keys(gui):
    actions.press_key("enter")
    for bad in ("alt", "win", "f4", "ctrl"):
        with pytest.raises(ValueError):
            actions.press_key(bad)
    assert gui.calls == [("press", "enter")]


def test_click_validates_button(gui):
    with pytest.raises(ValueError):
        actions.click("evil")
    actions.click("left", True)
    assert gui.calls == [("click", "left", 2)]


def test_type_text_checks_and_truncates(gui):
    with pytest.raises(TypeError):
        actions.type_text(123)
    actions.type_text("a" * 500)
    assert gui.calls == [("write", "a" * 200)]