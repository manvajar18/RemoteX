import asyncio
import io
import sys
import threading
import time

import mss
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from PIL import Image, ImageDraw

from routers.control import state          # same kill switch as the mouse and keyboard
from security.auth import authenticate_token

router = APIRouter(tags=["Screen"])

AUTH_TIMEOUT = 5
RECHECK_SECONDS = 2
DEFAULTS = {"width": 1280, "quality": 70, "fps": 12}
LIMITS = {"width": (320, 1920), "quality": (20, 90), "fps": (1, 30)}
MAX_IN_FLIGHT = 3        # pictures sent but not yet confirmed by the phone
ACK_TIMEOUT = 3.0        # seconds without any confirmation before we start again

_local = threading.local()   # mss must be created in the thread that uses it


def _sct():
    if not hasattr(_local, "sct"):
        _local.sct = mss.mss()
    return _local.sct


def _cursor_pos():
    """Real mouse position on Windows, or None on other systems."""
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes

    point = wintypes.POINT()
    if not ctypes.windll.user32.GetCursorPos(ctypes.byref(point)):
        return None
    return point.x, point.y


def _draw_cursor(img, x, y):
    """Draws a small white arrow with a black border. (x, y) is the tip."""
    shape = [(0, 0), (0, 17), (4, 13), (7, 20), (10, 19), (7, 12), (12, 12)]
    points = [(x + dx, y + dy) for dx, dy in shape]
    ImageDraw.Draw(img).polygon(points, fill="white", outline="black")


def grab_frame(width, quality):
    """Takes one screenshot. Returns (jpeg_bytes, (screen_w, screen_h), (frame_w, frame_h))."""
    monitor = _sct().monitors[1]                         # monitor 1 = main screen
    shot = _sct().grab(monitor)
    img = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
    screen_size = img.size
    if img.width > width:
        height = round(img.height * width / img.width)
        img = img.resize((width, height), Image.LANCZOS)

    pos = _cursor_pos()                                  # mss does not capture the cursor
    if pos:
        scale = img.width / screen_size[0]
        cx = (pos[0] - monitor["left"]) * scale
        cy = (pos[1] - monitor["top"]) * scale
        if 0 <= cx < img.width and 0 <= cy < img.height:
            _draw_cursor(img, cx, cy)

    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=quality, subsampling=0)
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
    # Flow control: count pictures sent and pictures the phone has confirmed.
    # It starts working after the first {"type":"ack"}, so older apps still work.
    flow = {"sent": 0, "acked": 0, "ack_mode": False, "last_ack": time.monotonic()}

    # 2. A helper task listens for "ack" and "config" messages from the phone
    async def reader():
        try:
            while True:
                try:
                    msg = await ws.receive_json()
                except ValueError:
                    continue
                if not isinstance(msg, dict):
                    continue
                kind = msg.get("type")
                if kind == "ack":
                    flow["acked"] += 1
                    flow["ack_mode"] = True
                    flow["last_ack"] = time.monotonic()
                elif kind == "config":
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

            if flow["ack_mode"]:                             # wait while too many pictures are on the way
                while flow["sent"] - flow["acked"] >= MAX_IN_FLIGHT and not reader_task.done():
                    if time.monotonic() - flow["last_ack"] > ACK_TIMEOUT:
                        flow["acked"] = flow["sent"]         # confirmations were lost: start again
                        break
                    await asyncio.sleep(0.01)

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
            flow["sent"] += 1
            await asyncio.sleep(max(0.0, 1.0 / settings["fps"] - (time.monotonic() - started)))
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        reader_task.cancel()