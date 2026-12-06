import asyncio
import io
import threading
import time

import mss
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from PIL import Image

from routers.control import state          # same kill switch as the mouse and keyboard
from security.auth import authenticate_token

router = APIRouter(tags=["Screen"])

AUTH_TIMEOUT = 5
RECHECK_SECONDS = 2
DEFAULTS = {"width": 960, "quality": 50, "fps": 15}
LIMITS = {"width": (320, 1920), "quality": (20, 90), "fps": (1, 30)}

_local = threading.local()   # mss must be created in the thread that uses it


def _sct():
    if not hasattr(_local, "sct"):
        _local.sct = mss.mss()
    return _local.sct


def grab_frame(width, quality):
    """Takes one screenshot. Returns (jpeg_bytes, (screen_w, screen_h), (frame_w, frame_h))."""
    shot = _sct().grab(_sct().monitors[1])               # monitor 1 = main screen
    img = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
    screen_size = img.size
    if img.width > width:
        height = round(img.height * width / img.width)
        img = img.resize((width, height), Image.BILINEAR)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=quality)
    return buf.getvalue(), screen_size, img.size


def _clamp(value, key):
    low, high = LIMITS[key]
    return max(low, min(high, int(value)))


async def _close(ws: WebSocket, code: int = 1008):
    try:
        await ws.close(code=code)
    except Exception:
        pass


@router.websocket("/ws/screen")
async def ws_screen(ws: WebSocket):
    await ws.accept()

    # 1. The first message must authenticate (same rule as /ws/input)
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

    settings = dict(DEFAULTS)

    # 2. A helper task listens for {"type":"config","width":..,"quality":..,"fps":..}
    async def reader():
        try:
            while True:
                try:
                    msg = await ws.receive_json()
                except ValueError:
                    continue
                if isinstance(msg, dict) and msg.get("type") == "config":
                    for key in settings:
                        if key in msg:
                            try:
                                settings[key] = _clamp(msg[key], key)
                            except (TypeError, ValueError):
                                pass
        except Exception:
            return        # client left

    reader_task = asyncio.create_task(reader())
    last_check = time.monotonic()
    last_size = None

    # 3. Send frames
    try:
        while not reader_task.done():
            started = time.monotonic()

            if started - last_check >= RECHECK_SECONDS:      # was this device revoked?
                if not authenticate_token(token, touch=False):
                    await _close(ws)
                    return
                last_check = started

            if not state["enabled"]:                         # kill switch
                await ws.send_json({"type": "error", "detail": "input disabled"})
                await asyncio.sleep(1)
                continue

            data, screen_size, frame_size = await asyncio.to_thread(
                grab_frame, settings["width"], settings["quality"])

            if (screen_size, frame_size) != last_size:       # tell the phone the sizes
                last_size = (screen_size, frame_size)
                await ws.send_json({
                    "type": "screen_info",
                    "screen_width": screen_size[0], "screen_height": screen_size[1],
                    "frame_width": frame_size[0], "frame_height": frame_size[1],
                })

            await ws.send_bytes(data)
            await asyncio.sleep(max(0.0, 1.0 / settings["fps"] - (time.monotonic() - started)))
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        reader_task.cancel()