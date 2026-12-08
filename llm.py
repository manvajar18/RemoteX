import json
import urllib.error
import urllib.request

from config import AI_MODEL, OLLAMA_URL


class AIError(Exception):
    """Ollama is not running, the model is missing, or the answer was unusable."""


def _call(path, payload=None, timeout=90):
    data = json.dumps(payload).encode() if payload is not None else None
    request = urllib.request.Request(
        OLLAMA_URL + path,
        data=data,
        method="POST" if payload is not None else "GET",
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.load(response)
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
        raise AIError(str(e))


def status():
    try:
        tags = _call("/api/tags", timeout=2)
    except AIError:
        return {"ollama_running": False, "model_installed": False}
    names = [m.get("name", "") for m in tags.get("models", [])]
    return {"ollama_running": True, "model_installed": AI_MODEL in names}


def ask(user_text, system_prompt, action_names):
    """Returns {"action": ..., "args": {...}, "reply": "..."} chosen from action_names only."""
    schema = {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": list(action_names)},
            "args": {"type": "object"},
            "reply": {"type": "string"},
        },
        "required": ["action", "args", "reply"],
    }
    answer = _call("/api/chat", {
        "model": AI_MODEL,
        "stream": False,
        "format": schema,                       # the answer must fit this JSON shape
        "keep_alive": "10m",                    # keep the model in memory between commands
        "options": {"temperature": 0},          # same input gives the same output
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_text},
        ],
    })
    try:
        return json.loads(answer["message"]["content"])
    except (KeyError, TypeError, ValueError):
        raise AIError("unusable answer from the model")