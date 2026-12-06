import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

import actions
from config import ACCESS_TOKEN
from main import app
from routers import control, screen

client = TestClient(app)


def fake_frame(width, quality):
    return b"\xff\xd8fake-jpeg", (1920, 1080), (width, 540)


def test_screen_rejects_bad_token():
    with client.websocket_connect("/ws/screen") as ws:
        ws.send_json({"type": "auth", "token": "wrong"})
        with pytest.raises(WebSocketDisconnect):
            ws.receive_json()


def test_screen_sends_info_then_jpeg(monkeypatch):
    monkeypatch.setattr(screen, "grab_frame", fake_frame)
    with client.websocket_connect("/ws/screen") as ws:
        ws.send_json({"type": "auth", "token": ACCESS_TOKEN})
        assert ws.receive_json()["type"] == "auth_ok"
        info = ws.receive_json()
        assert info["type"] == "screen_info"
        assert info["screen_width"] == 1920
        assert ws.receive_bytes().startswith(b"\xff\xd8")


def test_screen_stops_when_kill_switch_is_off(monkeypatch):
    monkeypatch.setattr(screen, "grab_frame", fake_frame)
    monkeypatch.setitem(control.state, "enabled", False)
    with client.websocket_connect("/ws/screen") as ws:
        ws.send_json({"type": "auth", "token": ACCESS_TOKEN})
        assert ws.receive_json()["type"] == "auth_ok"
        assert ws.receive_json()["detail"] == "input disabled"


def test_blocked_combo_is_refused():
    with pytest.raises(ValueError):
        actions.press_combo("ctrl+alt+delete")