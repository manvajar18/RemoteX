import asyncio
import json
import time

import websockets


def read_token():
    for line in open(".env", encoding="utf-8"):
        if line.startswith("REMOTEX_ACCESS_TOKEN="):
            return line.split("=", 1)[1].strip()


async def main():
    async with websockets.connect("ws://127.0.0.1:8000/ws/screen", max_size=None) as ws:
        await ws.send(json.dumps({"type": "auth", "token": read_token()}))
        print("auth:", await ws.recv())
        frames, total, saved = 0, 0, False
        start = time.time()
        while time.time() - start < 5:
            msg = await ws.recv()
            if isinstance(msg, bytes):
                frames += 1
                total += len(msg)
                if not saved:
                    open("test_frame.jpg", "wb").write(msg)
                    saved = True
            else:
                print("info:", msg)
        print(f"{frames / 5:.1f} frames/s, {total / max(frames, 1) / 1024:.0f} KB per frame")


asyncio.run(main())