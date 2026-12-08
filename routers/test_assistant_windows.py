import pytest
from fastapi.testclient import TestClient

import actions
import llm
import window_control as wc
from config import ACCESS_TOKEN
from main import app
from routers import assistant

client = TestClient(app)
HEAD = {"Authorization": f"Bearer {ACCESS_TOKEN}"}

WINDOWS = [
    {"hwnd": 1, "pid": 10, "title": "Google Chrome", "exe": "chrome", "cls": "Chrome_WidgetWin_1"},
    {"hwnd": 2, "pid": 10, "title": "Inbox - Gmail - Google Chrome", "exe": "chrome", "cls": "Chrome_WidgetWin_1"},
    {"hwnd": 3, "pid": 20, "title": "Untitled - Notepad", "exe": "notepad", "cls": "Notepad"},
    {"hwnd": 4, "pid": 30, "title": "Windows PowerShell", "exe": "powershell", "cls": "CASCADIA"},
    {"hwnd": 5, "pid": 40, "title": "Downloads", "exe": "explorer", "cls": "CabinetWClass"},
    {"hwnd": 6, "pid": 40, "title": "Documents", "exe": "explorer", "cls": "CabinetWClass"},
    {"hwnd": 7, "pid": 40, "title": "Program Manager", "exe": "explorer", "cls": "Progman"},
    {"hwnd": 8, "pid": 50, "title": "Code - RemoteX", "exe": "code", "cls": "Chrome_WidgetWin_1"},
]


def ids(windows):
    return sorted(w["hwnd"] for w in windows)


@pytest.fixture(autouse=True)
def isolated_log(monkeypatch, tmp_path):
    monkeypatch.setattr(assistant, "LOG_FILE", str(tmp_path / "log.jsonl"))


def model_says(monkeypatch, decision):
    monkeypatch.setattr(llm, "ask", lambda text, prompt, names: decision)


def test_win_m_is_an_approved_combo():
    assert "win+m" in actions.ALLOWED_COMBOS


def test_named_app_closes_all_its_windows():
    assert ids(wc.pick("chrome", WINDOWS)) == [1, 2]
    assert ids(wc.pick("notepad", WINDOWS)) == [3]


def test_file_manager_closes_only_one_explorer_window():
    result = wc.pick("file manager", WINDOWS)
    assert len(result) == 1 and result[0]["exe"] == "explorer"


def test_protected_windows_are_never_closed():
    assert wc.pick("powershell", WINDOWS) == []
    assert wc.pick("program manager", WINDOWS) == []                  # the desktop itself
    assert wc.pick("code", WINDOWS, protected_pids={50}) == []        # the app that started the server


def test_active_window_and_unknown_names():
    assert ids(wc.pick("active", WINDOWS, foreground=3)) == [3]
    assert wc.pick("active", WINDOWS, foreground=4) == []             # PowerShell is protected
    assert wc.pick("zzzz qqqq", WINDOWS) == []


def test_show_desktop_presses_win_m(monkeypatch):
    pressed = []
    monkeypatch.setattr(actions, "press_combo", pressed.append)
    model_says(monkeypatch, {"action": "show_desktop", "args": {}, "reply": "ok"})
    r = client.post("/assistant/command", json={"text": "go to the home screen"}, headers=HEAD).json()
    assert r["status"] == "done"
    assert pressed == ["win+m"]


def test_close_app_reports_what_was_closed(monkeypatch):
    monkeypatch.setattr(wc, "close", lambda query: (2, "Chrome"))
    model_says(monkeypatch, {"action": "close_app", "args": {"app": "chrome"}, "reply": "ok"})
    r = client.post("/assistant/command", json={"text": "close chrome"}, headers=HEAD).json()
    assert r == {"status": "done", "action": "close_app", "reply": "Closing 2 Chrome windows."}


def test_close_app_not_found(monkeypatch):
    monkeypatch.setattr(wc, "close", lambda query: (0, None))
    model_says(monkeypatch, {"action": "close_app", "args": {"app": "zzzz"}, "reply": "ok"})
    r = client.post("/assistant/command", json={"text": "close zzzz"}, headers=HEAD).json()
    assert r["status"] == "not_found"