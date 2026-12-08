import difflib
import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

HOME = Path.home()

# Folders the assistant may open files from. Add or remove folders here.
# If your Documents live inside OneDrive, add HOME / "OneDrive" / "Documents".
FILE_ROOTS = [HOME / name for name in ("Desktop", "Documents", "Downloads", "Pictures", "Videos", "Music")]

# Only these file types can be opened. Programs and scripts are NOT here on purpose.
SAFE_EXTENSIONS = {
    ".txt", ".md", ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".csv", ".rtf",
    ".odt", ".ods", ".odp", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp",
    ".mp3", ".wav", ".flac", ".m4a", ".mp4", ".mkv", ".avi", ".mov", ".webm",
}

# Apps whose name contains one of these words can never be opened by voice.
BLOCKED_APP_WORDS = ("uninstall", "command prompt", "powershell", "terminal", "registry editor", "regedit")

# Simple apps that always work, even if Windows does not list them.
BUILTIN_APPS = [("Notepad", "notepad.exe"), ("Calculator", "calc.exe"),
                ("Paint", "mspaint.exe"), ("File Explorer", "explorer.exe")]

# Words people say, and the app name they mean.
ALIASES = {"file manager": "file explorer", "files": "file explorer", "explorer": "file explorer",
           "vs code": "visual studio code", "vscode": "visual studio code"}

SKIP_DIRS = {"node_modules", ".git", "venv", ".venv", "__pycache__", "site-packages", "$RECYCLE.BIN"}
MAX_DEPTH = 5               # how many folder levels deep to look
MAX_ITEMS = 60000           # stop after this many files
MIN_SCORE = 0.6             # how close a spoken name must be to a real name
APP_CACHE_SECONDS = 600
FILE_CACHE_SECONDS = 300

_lock = threading.Lock()
_apps_cache = {"time": 0.0, "items": []}
_files_cache = {"time": 0.0, "docs": [], "docs_norm": [], "dirs": [], "dirs_norm": []}


# ------------------------------------------------------------ name matching

def _norm(text):
    return re.sub(r"[^a-z0-9 ]+", " ", text.lower()).strip()


def _best_index(query, norms):
    """Index of the best matching name (norms are already normalised), or None."""
    q = _norm(query)
    q = ALIASES.get(q, q)
    if not q:
        return None
    best, best_key = None, None
    matcher = difflib.SequenceMatcher()
    matcher.set_seq2(q)
    for i, n in enumerate(norms):
        if not n:
            continue
        if n == q:
            score = 1.0
        elif n.startswith(q) or q in n.split():
            score = 0.9
        elif q in n:
            score = 0.85
        else:
            matcher.set_seq1(n)
            if matcher.real_quick_ratio() < MIN_SCORE or matcher.quick_ratio() < MIN_SCORE:
                continue
            score = matcher.ratio()
        if score < MIN_SCORE:
            continue
        key = (score, -len(n))                    # equal score: the shorter name wins
        if best_key is None or key > best_key:
            best, best_key = i, key
    return best


# ------------------------------------------------------------ apps

def _allowed_app(name):
    lower = name.lower()
    return not any(word in lower for word in BLOCKED_APP_WORDS)


def _scan_apps():
    items = []
    if sys.platform == "win32":
        command = "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-StartApps | ConvertTo-Json -Compress"
        try:
            out = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", command],
                capture_output=True, text=True, encoding="utf-8", timeout=40,
                creationflags=0x08000000)             # no console window
            data = json.loads(out.stdout) if out.stdout.strip() else []
        except (OSError, subprocess.SubprocessError, ValueError):
            data = []
        if isinstance(data, dict):
            data = [data]
        for entry in data:
            name, appid = entry.get("Name"), entry.get("AppID")
            if name and appid:
                items.append({"name": name, "appid": appid, "exe": None})
    known = {i["name"].lower() for i in items}
    for name, exe in BUILTIN_APPS:
        if name.lower() not in known:
            items.append({"name": name, "appid": None, "exe": exe})
    unique, seen = [], set()
    for item in items:
        key = item["name"].lower()
        if key not in seen and _allowed_app(item["name"]):
            seen.add(key)
            unique.append(item)
    return unique


def apps():
    with _lock:
        if not _apps_cache["items"] or time.time() - _apps_cache["time"] > APP_CACHE_SECONDS:
            _apps_cache["items"] = _scan_apps()
            _apps_cache["time"] = time.time()
        return list(_apps_cache["items"])


def find_app(query):
    items = [i for i in apps() if _allowed_app(i["name"])]
    index = _best_index(query, [_norm(i["name"]) for i in items])
    return None if index is None else items[index]


def launch_app(item):
    if item.get("appid"):
        subprocess.Popen(["explorer.exe", "shell:AppsFolder\\" + item["appid"]])
    else:
        subprocess.Popen([item["exe"]])


# ------------------------------------------------------------ files and folders

def _scan_files():
    docs, dirs = [], []
    for root in FILE_ROOTS:
        if not root.is_dir():
            continue
        base = os.path.realpath(str(root))
        dirs.append((base, _norm(root.name)))
        base_depth = base.count(os.sep)
        for folder, subdirs, names in os.walk(base):
            depth = folder.count(os.sep) - base_depth
            if depth >= MAX_DEPTH:
                subdirs[:] = []
            else:
                subdirs[:] = [d for d in subdirs if d not in SKIP_DIRS and not d.startswith(".")]
            for d in subdirs:
                dirs.append((os.path.join(folder, d), _norm(d)))
            for n in names:
                if Path(n).suffix.lower() in SAFE_EXTENSIONS:
                    docs.append((os.path.join(folder, n), _norm(Path(n).stem)))
            if len(docs) + len(dirs) >= MAX_ITEMS:
                break
    return docs, dirs


def _files():
    with _lock:
        if time.time() - _files_cache["time"] > FILE_CACHE_SECONDS:
            docs, dirs = _scan_files()
            _files_cache.update(time=time.time(), docs=docs, dirs=dirs,
                                docs_norm=[n for _, n in docs], dirs_norm=[n for _, n in dirs])
        return _files_cache


def find_path(query, want_dir):
    cache = _files()
    pool = cache["dirs"] if want_dir else cache["docs"]
    norms = cache["dirs_norm"] if want_dir else cache["docs_norm"]
    index = _best_index(query, norms)
    return None if index is None else pool[index][0]


def _inside_roots(path):
    real = os.path.normcase(os.path.realpath(path))
    for root in FILE_ROOTS:
        r = os.path.normcase(os.path.realpath(str(root)))
        if real == r or real.startswith(r + os.sep):
            return True
    return False


def _startfile(path):
    os.startfile(path)                                  # Windows only: opens with the default program


def open_path(path):
    """Last safety check before anything is opened."""
    if not _inside_roots(path):
        raise ValueError("outside the allowed folders")
    if os.path.isfile(path) and Path(path).suffix.lower() not in SAFE_EXTENSIONS:
        raise ValueError("file type not allowed")
    if not os.path.exists(path):
        raise ValueError("path does not exist")
    _startfile(path)


def refresh(apps_too=True, files_too=True):
    """Forget the cached lists so the next use scans again."""
    with _lock:
        if apps_too:
            _apps_cache.update(time=0.0, items=[])
        if files_too:
            _files_cache["time"] = 0.0
    result = {}
    if apps_too:
        result["apps"] = len(apps())
    if files_too:
        cache = _files()
        result["files"] = len(cache["docs"])
        result["folders"] = len(cache["dirs"])
    return result