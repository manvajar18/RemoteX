import json
import threading
import time

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

import assistant_actions as aa
import device_index as dev
import llm
from config import AI_ENABLED, AI_MODEL
from routers.control import state              # the same kill switch as mouse and keyboard
from security.auth import verify_token

router = APIRouter(prefix="/assistant", tags=["Assistant"], dependencies=[Depends(verify_token)])

LOG_FILE = "assistant_log.jsonl"
_lock = threading.Lock()


class CommandIn(BaseModel):
    text: str = Field(min_length=1, max_length=300)


def _log(**event):
    event["time"] = time.strftime("%Y-%m-%d %H:%M:%S")
    with _lock:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(event) + "\n")


def _check_ready():
    if not AI_ENABLED:
        raise HTTPException(503, "AI assistant is not installed")
    if not state["enabled"]:
        raise HTTPException(423, "input disabled")


@router.get("/status")
def status():
    info = llm.status() if AI_ENABLED else {"ollama_running": False, "model_installed": False}
    ready = AI_ENABLED and info["ollama_running"] and info["model_installed"]
    return {"enabled": AI_ENABLED, "model": AI_MODEL, "ready": ready, **info}


@router.post("/command")
def command(body: CommandIn):
    _check_ready()
    try:
        decision = llm.ask(body.text, aa.build_prompt(), list(aa.ACTIONS) + ["unknown"])
    except llm.AIError:
        _log(text=body.text, status="ai_error")
        raise HTTPException(503, "AI assistant is not available")

    action = decision.get("action")
    args = decision.get("args") if isinstance(decision.get("args"), dict) else {}

    if action not in aa.ACTIONS:                      # "unknown", or a name the model invented
        _log(text=body.text, action=str(action), status="unknown")
        return {"status": "unknown", "reply": "Sorry, I cannot do that."}

    try:
        reply = aa.ACTIONS[action]["run"](args)
    except aa.NotFound as e:
        _log(text=body.text, action=action, args=args, status="not_found")
        return {"status": "not_found", "action": action, "reply": str(e)}
    except (KeyError, TypeError, ValueError, OSError):
        _log(text=body.text, action=action, args=args, status="error")
        return {"status": "error", "action": action, "reply": "I could not do that."}

    _log(text=body.text, action=action, args=args, status="done", reply=reply)
    return {"status": "done", "action": action, "reply": reply}


@router.post("/refresh")
def refresh():
    """Scan the laptop again (use after installing a new app or adding files)."""
    return dev.refresh()


@router.get("/log")
def log(limit: int = Query(20, ge=1, le=100)):
    try:
        with open(LOG_FILE, encoding="utf-8") as f:
            lines = f.read().splitlines()[-limit:]
    except FileNotFoundError:
        lines = []
    return {"events": [json.loads(line) for line in reversed(lines)]}