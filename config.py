import os
from dotenv import load_dotenv

load_dotenv()

ACCESS_TOKEN = os.getenv("REMOTEX_ACCESS_TOKEN")

if not ACCESS_TOKEN:
    raise RuntimeError("RemoteX access token is missing! Check your .env file.")

DEVICE_NAME = os.getenv("REMOTEX_DEVICE_NAME", "ASUS TUF A15")

DB_PATH = os.getenv("REMOTEX_DB_PATH", "remotex.db")
PAIRING_CODE_TTL = 300        # seconds a code stays valid
MAX_PAIR_ATTEMPTS = 5         # wrong tries before the code is cancelled

ALERT_CPU = 90        # percent
ALERT_RAM = 90        # percent
ALERT_DISK = 90       # percent full
ALERT_BATTERY = 20    # percent, only when not charging

OLLAMA_URL = os.getenv("REMOTEX_OLLAMA_URL", "http://127.0.0.1:11434")
AI_MODEL = os.getenv("REMOTEX_AI_MODEL", "qwen2.5:3b")
AI_ENABLED = os.getenv("REMOTEX_AI_ENABLED", "1") == "1"    # the installer sets 0 when the user skips the AI