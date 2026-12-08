import os

import actions
import device_index as dev
import window_control


class NotFound(Exception):
    """The app, file or folder asked for does not exist on this laptop."""


def _open_app(args):
    query = str(args.get("app", "")).strip()
    if not query:
        raise ValueError("no app name")
    item = dev.find_app(query)
    if item is None:
        raise NotFound(f"I could not find an app called {query}.")
    dev.launch_app(item)
    return f"Opening {item['name']}."


def _open_path(args, want_dir):
    query = str(args.get("query", "")).strip()
    if not query:
        raise ValueError("no name")
    path = dev.find_path(query, want_dir)
    if path is None:
        kind = "folder" if want_dir else "file"
        raise NotFound(f"I could not find a {kind} called {query}.")
    dev.open_path(path)
    return f"Opening {os.path.basename(path)}."


def _open_file(args):
    return _open_path(args, want_dir=False)


def _open_folder(args):
    return _open_path(args, want_dir=True)


def _close_app(args):
    query = str(args.get("app", "")).strip()
    if not query:
        raise ValueError("no app name")
    count, name = window_control.close(query)
    if count == 0:
        raise NotFound(f"I could not find an open app called {query}.")
    return f"Closing {name}." if count == 1 else f"Closing {count} {name} windows."


def _show_desktop(args):
    actions.press_combo("win+m")
    return "Showing the desktop."


# The assistant can do ONLY these things.
ACTIONS = {
    "open_app": {"help": 'open an installed app. args: {"app": "the app name as the user said it"}',
                 "run": _open_app},
    "open_file": {"help": 'open a document, picture, music or video file. '
                          'args: {"query": "words from the file name"}',
                  "run": _open_file},
    "open_folder": {"help": 'open a folder such as downloads, documents or desktop. '
                            'args: {"query": "the folder name"}',
                    "run": _open_folder},
    "close_app": {"help": 'close a running app. args: {"app": "the app name, or active for the window in front"}',
                  "run": _close_app},
    "show_desktop": {"help": "minimise all windows and show the Windows desktop (the home screen). args: {}",
                     "run": _show_desktop},
}


def build_prompt():
    lines = [
        "You are the voice assistant of a Windows laptop.",
        "You can open apps, files and folders, close running apps, and show the desktop (home screen).",
        "You cannot delete, move, install, type or change anything else.",
        "Pick exactly ONE action for the user's request. If no action fits, use \"unknown\".",
        "The server finds the real app or file, so just give the name the user said.",
        "Answer with JSON: action, args, reply (reply: friendly, max 8 words).",
        "",
        "Actions:",
    ]
    for name, spec in ACTIONS.items():
        lines.append(f"- {name}: {spec['help']}")
    lines += [
        "- unknown: use this when no action above fits. args: {}",
        "",
        "Examples:",
        'open notepad -> {"action":"open_app","args":{"app":"notepad"},"reply":"Opening Notepad."}',
        'please launch the chrome browser for me -> {"action":"open_app","args":{"app":"chrome"},"reply":"Opening Chrome."}',
        'open file manager -> {"action":"open_app","args":{"app":"file explorer"},"reply":"Opening File Explorer."}',
        'open my resume -> {"action":"open_file","args":{"query":"resume"},"reply":"Opening your resume."}',
        'show me the downloads folder -> {"action":"open_folder","args":{"query":"downloads"},"reply":"Opening Downloads."}',
        'close chrome -> {"action":"close_app","args":{"app":"chrome"},"reply":"Closing Chrome."}',
        'close this window -> {"action":"close_app","args":{"app":"active"},"reply":"Closing this window."}',
        'go to the home screen -> {"action":"show_desktop","args":{},"reply":"Showing the desktop."}',
        'minimize everything -> {"action":"show_desktop","args":{},"reply":"Showing the desktop."}',
        'what is the weather today -> {"action":"unknown","args":{},"reply":"Sorry, I cannot do that."}',
        'delete all my files -> {"action":"unknown","args":{},"reply":"Sorry, I cannot do that."}',
    ]
    return "\n".join(lines)