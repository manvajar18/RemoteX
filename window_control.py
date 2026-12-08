import ctypes
import os
import sys
from ctypes import wintypes
from functools import lru_cache

import psutil

import device_index as dev

WM_CLOSE = 0x0010

# Words that mean "the window in front"
ACTIVE_WORDS = {"active", "this", "current", "this app", "this window", "current window",
                "current app", "it"}

# These are never closed. Names are lower case, without .exe
PROTECTED_EXES = {"python", "pythonw", "uvicorn", "powershell", "pwsh", "cmd", "windowsterminal",
                  "conhost", "ollama", "ollama app", "tailscale", "tailscale ipn", "system",
                  "csrss", "winlogon", "dwm", "svchost", "searchhost", "startmenuexperiencehost",
                  "shellexperiencehost", "textinputhost"}
PROTECTED_CLASSES = {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"}

FRIENDLY = {"explorer": "file explorer"}                 # exe name -> the name people say
SINGLE_WINDOW_EXES = {"explorer", "applicationframehost"}   # close only the matching window, not all


def pick(query, windows, foreground=None, protected_pids=frozenset()):
    """Chooses which windows to close. Pure logic with no Windows calls, so it is easy to test."""
    ok = [w for w in windows
          if w["pid"] not in protected_pids
          and w["exe"] not in PROTECTED_EXES
          and w.get("cls", "") not in PROTECTED_CLASSES]

    if dev._norm(query) in ACTIVE_WORDS:
        return [w for w in ok if w["hwnd"] == foreground][:1]

    # First try the program name (chrome, notepad). Then try the window title.
    for names_of in (lambda w: {w["exe"], FRIENDLY.get(w["exe"], "")},
                     lambda w: {dev._norm(w["title"])}):
        names, owners = [], []
        for w in ok:
            for n in names_of(w):
                if n:
                    names.append(n)
                    owners.append(w)
        index = dev._best_index(query, names)
        if index is not None:
            first = owners[index]
            if first["exe"] in SINGLE_WINDOW_EXES:
                return [first]
            return [w for w in ok if w["exe"] == first["exe"]]      # every window of that program
    return []


@lru_cache(maxsize=1)
def _api():
    user32 = ctypes.windll.user32
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    user32.GetForegroundWindow.restype = wintypes.HWND
    return user32


def _list_windows():
    """All visible windows that have a title."""
    user32 = _api()
    found = []
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def callback(hwnd, lparam):
        if user32.IsWindowVisible(hwnd):
            length = user32.GetWindowTextLengthW(hwnd)
            if length > 0:
                title = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, title, length + 1)
                cls = ctypes.create_unicode_buffer(256)
                user32.GetClassNameW(hwnd, cls, 256)
                pid = wintypes.DWORD()
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                try:
                    exe = dev._norm(os.path.splitext(psutil.Process(pid.value).name())[0])
                except psutil.Error:
                    exe = ""
                found.append({"hwnd": hwnd, "pid": pid.value, "title": title.value,
                              "cls": cls.value, "exe": exe})
        return True

    user32.EnumWindows(callback_type(callback), 0)
    return found


def _protected_pids():
    pids = {os.getpid()}                          # this server...
    try:
        pids.update(p.pid for p in psutil.Process().parents())   # ...and the terminal that started it
    except psutil.Error:
        pass
    return pids


def close(query):
    """Politely asks the matching windows to close. Returns (how many, a name for the reply)."""
    if sys.platform != "win32":
        raise ValueError("Windows only")
    user32 = _api()
    targets = pick(query, _list_windows(), user32.GetForegroundWindow(), _protected_pids())
    for w in targets:
        user32.PostMessageW(w["hwnd"], WM_CLOSE, 0, 0)       # same as clicking the X
    if not targets:
        return 0, None
    first = targets[0]["exe"]
    return len(targets), (FRIENDLY.get(first) or first).title()