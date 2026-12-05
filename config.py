import os
from dotenv import load_dotenv

load_dotenv()

ACCESS_TOKEN = os.getenv("REMOTEX_ACCESS_TOKEN")

if not ACCESS_TOKEN:
    raise RuntimeError("RemoteX access token is missing! Check your .env file.")

DEVICE_NAME = os.getenv("REMOTEX_DEVICE_NAME", "ASUS TUF A15")