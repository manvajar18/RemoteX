import pytest
from fastapi.testclient import TestClient

import assistant_actions as aa
import device_index as dev
import llm
from config import ACCESS_TOKEN
from main import app
from routers import assistant, control

client = TestClient(app)
HEAD = {"Authorization": f"Bearer {ACCESS_TOKEN}"}

CHROME = {"name": "Google Chrome", "appid": "chrome-id", "exe": None}
POWERSHELL = {"name": "Windows PowerShell", "appid": "ps-id", "exe": None}


@pytest.fixture(autouse=True)
def isolated_log(monkeypatch, tmp_path):
    monkeypatch.setattr(assistant, "LOG_FILE", str(tmp_path / "log.jsonl"))


def model_says(monkeypatch, decision):
    monkeypatch.setattr(llm, "ask", lambda text, prompt, names: decision)


def test_command_needs_token():
    assert client.post("/assistant/command", json={"text": "hi"}).status_code == 401


def test_invented_action_is_unknown(monkeypatch):
    model_says(monkeypatch, {"action": "format_disk", "args": {}, "reply": "ok"})
    r = client.post("/assistant/command", json={"text": "wipe it"}, headers=HEAD)
    assert r.json()["status"] == "unknown"


def test_open_app_launches_the_matching_app(monkeypatch):
    launched = []
    monkeypatch.setattr(dev, "apps", lambda: [CHROME])
    monkeypatch.setattr(dev, "launch_app", lambda item: launched.append(item["name"]))
    model_says(monkeypatch, {"action": "open_app", "args": {"app": "chrome"}, "reply": "ok"})
    r = client.post("/assistant/command", json={"text": "open chrome"}, headers=HEAD).json()
    assert r["status"] == "done"
    assert launched == ["Google Chrome"]


def test_unknown_app_is_not_found(monkeypatch):
    launched = []
    monkeypatch.setattr(dev, "apps", lambda: [CHROME])
    monkeypatch.setattr(dev, "launch_app", lambda item: launched.append(item))
    model_says(monkeypatch, {"action": "open_app", "args": {"app": "zzzz qqqq"}, "reply": "ok"})
    r = client.post("/assistant/command", json={"text": "open zzzz"}, headers=HEAD).json()
    assert r["status"] == "not_found"
    assert launched == []


def test_blocked_app_is_never_opened(monkeypatch):
    launched = []
    monkeypatch.setattr(dev, "apps", lambda: [POWERSHELL, CHROME])
    monkeypatch.setattr(dev, "launch_app", lambda item: launched.append(item))
    model_says(monkeypatch, {"action": "open_app", "args": {"app": "powershell"}, "reply": "ok"})
    r = client.post("/assistant/command", json={"text": "open powershell"}, headers=HEAD).json()
    assert r["status"] == "not_found"
    assert launched == []


def test_files_only_safe_types_inside_approved_folders(monkeypatch, tmp_path):
    (tmp_path / "My Resume.pdf").write_text("x")
    (tmp_path / "tool.bat").write_text("x")
    (tmp_path / "Projects").mkdir()
    monkeypatch.setattr(dev, "FILE_ROOTS", [tmp_path])
    dev.refresh(apps_too=False)

    resume = dev.find_path("resume", want_dir=False)
    assert resume.endswith("My Resume.pdf")
    assert dev.find_path("tool", want_dir=False) is None            # .bat is never indexed
    assert dev.find_path("projects", want_dir=True).endswith("Projects")

    opened = []
    monkeypatch.setattr(dev, "_startfile", opened.append)
    dev.open_path(resume)
    assert opened == [resume]
    with pytest.raises(ValueError):
        dev.open_path(str(tmp_path / "tool.bat"))                   # file type not allowed
    with pytest.raises(ValueError):
        dev.open_path(str(tmp_path.parent / "other.txt"))           # outside the approved folders


def test_kill_switch_blocks_the_assistant(monkeypatch):
    monkeypatch.setitem(control.state, "enabled", False)
    r = client.post("/assistant/command", json={"text": "hi"}, headers=HEAD)
    assert r.status_code == 423


def test_ollama_down_gives_503(monkeypatch):
    def down(*a, **k):
        raise llm.AIError("not running")
    monkeypatch.setattr(llm, "ask", down)
    r = client.post("/assistant/command", json={"text": "hi"}, headers=HEAD)
    assert r.status_code == 503