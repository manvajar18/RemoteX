import sys
from functools import lru_cache

MAX_MOVE = 200
MAX_SCROLL = 20
SCROLL_UNIT = 40
MAX_TEXT = 200

BUTTONS = {"left", "right", "middle"}
ALLOWED_KEYS = {
    "enter", "backspace", "tab", "esc", "space", "delete",
    "up", "down", "left", "right", "home", "end", "pageup", "pagedown",
}

# Only these combinations can be sent. Everything else is refused.
ALLOWED_COMBOS = {
    "ctrl+c": ("ctrl", "c"),
    "ctrl+v": ("ctrl", "v"),
    "ctrl+a": ("ctrl", "a"),
    "ctrl+z": ("ctrl", "z"),
    "alt+tab": ("alt", "tab"),
    "win": ("win",),
    "win+m": ("win", "m"),        # minimise all windows = show the desktop
}

class _FastGui:
    """Mouse through direct Windows calls (fast), keyboard through pyautogui."""

    _FLAGS = {"left": (0x0002, 0x0004), "right": (0x0008, 0x0010), "middle": (0x0020, 0x0040)}
    _WHEEL = 0x0800

    def __init__(self):
        import ctypes
        from ctypes import wintypes

        import pyautogui

        pyautogui.FAILSAFE = False   # a cursor in a screen corner must not crash the server
        pyautogui.PAUSE = 0          # no artificial delay (importing it also makes the process DPI aware)
        self._pg = pyautogui
        self._ctypes = ctypes
        self._point = wintypes.POINT
        self._user32 = ctypes.windll.user32

    def moveRel(self, x, y, **kw):
        p = self._point()
        self._user32.GetCursorPos(self._ctypes.byref(p))
        self._user32.SetCursorPos(p.x + x, p.y + y)      # Windows keeps the cursor on screen

    def click(self, button="left", clicks=1, **kw):
        down, up = self._FLAGS[button]
        for _ in range(clicks):
            self._user32.mouse_event(down, 0, 0, 0, 0)
            self._user32.mouse_event(up, 0, 0, 0, 0)

    def scroll(self, amount, **kw):
        self._user32.mouse_event(self._WHEEL, 0, 0, amount, 0)

    def write(self, text, **kw):
        self._pg.write(text, interval=0.0, _pause=False)

    def press(self, key, **kw):
        self._pg.press(key, _pause=False)

    def hotkey(self, *keys, **kw):
        self._pg.hotkey(*keys, interval=0.0, _pause=False)


@lru_cache(maxsize=1)
def _gui():
    if sys.platform == "win32":
        return _FastGui()
    import pyautogui

    pyautogui.FAILSAFE = False
    pyautogui.PAUSE = 0
    return pyautogui


def _clamp(value, low, high):
    return max(low, min(high, int(value)))


def move(dx, dy):
    _gui().moveRel(_clamp(dx, -MAX_MOVE, MAX_MOVE), _clamp(dy, -MAX_MOVE, MAX_MOVE), _pause=False)


def click(button="left", double=False):
    if button not in BUTTONS:
        raise ValueError("bad button")
    _gui().click(button=button, clicks=2 if double else 1, interval=0.0, _pause=False)


def scroll(dy):
    _gui().scroll(_clamp(dy, -MAX_SCROLL, MAX_SCROLL) * SCROLL_UNIT, _pause=False)


def type_text(text):
    if not isinstance(text, str):
        raise TypeError("text must be a string")
    _gui().write(text[:MAX_TEXT], interval=0.0, _pause=False)


def press_key(key):
    if key not in ALLOWED_KEYS:
        raise ValueError("key not allowed")
    _gui().press(key, _pause=False)


def press_combo(name):
    keys = ALLOWED_COMBOS.get(name)
    if keys is None:
        raise ValueError("combo not allowed")
    _gui().hotkey(*keys)

MEDIA_KEYS = {"volumeup", "volumedown", "volumemute", "playpause", "nexttrack", "prevtrack"}


def press_media(key, times=1):
    if key not in MEDIA_KEYS:
        raise ValueError("media key not allowed")
    for _ in range(_clamp(times, 1, 10)):
        _gui().press(key, _pause=False)