import asyncio
import time

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect

import actions
from security.auth import authenticate_token, verify_admin

router = APIRouter(tags=["Control"])

AUTH_TIMEOUT = 5              # seconds to send the auth message
RECHECK_SECONDS = 2           # how often the token is re-checked (catches revoked devices)
MAX_MESSAGES_PER_SECOND = 200

state = {"enabled": True}     # the kill switch


@router.get("/input/status", dependencies=[Depends(verify_admin)])
def input_status():
    return {"input_enabled": state["enabled"]}


@router.post("/input/disable", dependencies=[Depends(verify_admin)])
def input_disable():
    state["enabled"] = False
    return {"input_enabled": False}


@router.post("/input/enable", dependencies=[Depends(verify_admin)])
def input_enable():
    state["enabled"] = True
    return {"input_enabled": True}


async def _close(ws: WebSocket, code: int = 1008):
    try:
        await ws.close(code=code)
    except Exception:
        pass


def _handle(msg):
    """Runs one message. Returns a reply dict, or None when nothing needs to be sent back."""
    if not isinstance(msg, dict):
        return {"type": "error", "detail": "bad message"}

    kind = msg.get("type")
    if kind == "ping":
        return {"type": "pong"}
    if not state["enabled"]:
        return {"type": "error", "detail": "input disabled"}

    try:
        if kind == "move":
            actions.move(msg["dx"], msg["dy"])
        elif kind == "click":
            actions.click(msg.get("button", "left"), bool(msg.get("double", False)))
        elif kind == "scroll":
            actions.scroll(msg["dy"])
        elif kind == "type":
            actions.type_text(msg["text"])
        elif kind == "key":
            actions.press_key(msg["key"])
        elif kind == "key":
            actions.press_key(msg["key"])
        elif kind == "combo":
            actions.press_combo(msg["name"])
        else:
        
            return {"type": "error", "detail": "unknown type"}
    except (KeyError, TypeError, ValueError):
        return {"type": "error", "detail": "bad arguments"}
    return None


@router.websocket("/ws/input")
async def ws_input(ws: WebSocket):
    await ws.accept()

    # 1. The first message must authenticate
    try:
        first = await asyncio.wait_for(ws.receive_json(), timeout=AUTH_TIMEOUT)
    except Exception:
        await _close(ws)
        return

    token = first.get("token") if isinstance(first, dict) and first.get("type") == "auth" else None
    if not isinstance(token, str) or not authenticate_token(token):
        await _close(ws)
        return
    await ws.send_json({"type": "auth_ok"})

    # 2. Receive and run input messages
    last_check = time.monotonic()
    window_start = last_check
    count = 0

    try:
        while True:
            try:
                msg = await ws.receive_json()
            except ValueError:
                await ws.send_json({"type": "error", "detail": "bad message"})
                continue

            now = time.monotonic()

            if now - last_check >= RECHECK_SECONDS:      # was this device revoked meanwhile?
                if not authenticate_token(token, touch=False):
                    await _close(ws)
                    return
                last_check = now

            if now - window_start >= 1:                  # simple rate limit
                window_start = now
                count = 0
            count += 1
            if count > MAX_MESSAGES_PER_SECOND:
                await ws.send_json({"type": "error", "detail": "rate limit"})
                continue

            reply = _handle(msg)
            if reply is not None:
                await ws.send_json(reply)
    except WebSocketDisconnect:
        return