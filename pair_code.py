"""Prints a fresh pairing code.

Usage:
    python pair_code.py                        (uses http://127.0.0.1:8000)
    python pair_code.py https://my-pc:8443     (another address)
    python pair_code.py https://127.0.0.1:8443 --insecure   (self-signed certificate on this laptop only)
"""
import json
import ssl
import sys
import urllib.error
import urllib.request

from dotenv import dotenv_values


def main():
    values = dotenv_values(".env")                    # reads the file only, never prints the token
    token = values.get("REMOTEX_ACCESS_TOKEN")
    if not token:
        print("REMOTEX_ACCESS_TOKEN was not found in .env. Run this from the backend folder.")
        return 1

    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    base = (args[0] if args else values.get("REMOTEX_URL") or "http://127.0.0.1:8000").rstrip("/")

    context = None
    if "--insecure" in sys.argv:                      # only for your own laptop with a self-signed certificate
        context = ssl.create_default_context()
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE

    request = urllib.request.Request(
        base + "/pairing/code",
        data=b"",
        method="POST",
        headers={"Authorization": "Bearer " + token},
    )
    try:
        with urllib.request.urlopen(request, timeout=5, context=context) as response:
            data = json.load(response)
    except urllib.error.HTTPError as e:
        print(f"The server answered {e.code}. Check that the token in .env matches the running server.")
        return 1
    except Exception as e:
        print(f"Cannot reach the server at {base}. Is it running?\n({e})")
        return 1

    minutes = data["expires_in_seconds"] // 60
    print()
    print(f"   Pairing code:  {data['code']}")
    print(f"   Valid for {minutes} minutes. It works only once.")
    print()
    return 0


if __name__ == "__main__":
    sys.exit(main())