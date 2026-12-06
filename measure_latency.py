import json
import statistics
import sys
import time

from websockets.sync.client import connect

from config import ACCESS_TOKEN

DEFAULT_URL = "ws://127.0.0.1:8000/ws/input"
RATE = 120        # moves per second, like the phone will send
SECONDS = 3


def send(ws, message):
    ws.send(json.dumps(message))


def ping(ws):
    """Returns (round trip in ms, number of other replies read before the pong)."""
    t0 = time.perf_counter()
    send(ws, {"type": "ping"})
    extra = 0
    while True:
        reply = json.loads(ws.recv())
        if reply.get("type") == "pong":
            return (time.perf_counter() - t0) * 1000, extra
        extra += 1


def paced_moves(ws):
    interval = 1.0 / RATE
    total = RATE * SECONDS
    start = time.perf_counter()
    for i in range(total):
        send(ws, {"type": "move", "dx": 1 if i % 2 == 0 else -1, "dy": 0})
        wait = start + (i + 1) * interval - time.perf_counter()
        if wait > 0:
            time.sleep(wait)
    elapsed = time.perf_counter() - start
    rtt, rejected = ping(ws)
    return total, elapsed, rtt, rejected


def cursor_cost():
    import actions

    n = 1000
    t0 = time.perf_counter()
    for i in range(n):
        actions.move(1 if i % 2 == 0 else -1, 0)
    return (time.perf_counter() - t0) / n * 1e6


def main(url):
    with connect(url) as ws:
        send(ws, {"type": "auth", "token": ACCESS_TOKEN})
        print("auth:", ws.recv())

        times = sorted(ping(ws)[0] for _ in range(100))
        print("1) ping round trip (ms): min %.2f  avg %.2f  p95 %.2f  max %.2f" % (
            times[0], statistics.mean(times), times[int(len(times) * 0.95)], times[-1]))

        time.sleep(1.1)   # let the server's one-second rate window reset

        total, elapsed, rtt, rejected = paced_moves(ws)
        print("2) %d moves sent in %.2f s (%.0f per second), rejected by the server: %d, final ping %.2f ms"
              % (total, elapsed, total / elapsed, rejected, rtt))

    print("3) one cursor move costs %.0f microseconds (local test, the cursor wiggles 1 pixel)" % cursor_cost())


if __name__ == "__main__":
    arg = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_URL
    main(arg if arg.startswith("ws") else DEFAULT_URL)