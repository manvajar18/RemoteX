import platform
import threading
import time

import psutil

from config import ALERT_BATTERY, ALERT_CPU, ALERT_DISK, ALERT_RAM

LIMITS = {"cpu": ALERT_CPU, "ram": ALERT_RAM, "disk": ALERT_DISK, "battery": ALERT_BATTERY}
MB = 1024 * 1024
GB = 1024 ** 3

_net_lock = threading.Lock()
_net = {"t": None, "sent": 0, "recv": 0, "up": 0.0, "down": 0.0}

_proc_lock = threading.Lock()
_procs = {}


def cpu_info():
    freq = psutil.cpu_freq()
    return {
        "percent": psutil.cpu_percent(interval=0.2),
        "logical_cores": psutil.cpu_count(logical=True),
        "physical_cores": psutil.cpu_count(logical=False),
        "freq_mhz": round(freq.current) if freq else None,
    }


def memory_info():
    vm = psutil.virtual_memory()
    sw = psutil.swap_memory()
    return {
        "percent": vm.percent,
        "used_gb": round(vm.used / GB, 1),
        "total_gb": round(vm.total / GB, 1),
        "swap_percent": sw.percent,
    }


def disks():
    result = []
    for part in psutil.disk_partitions(all=False):
        if "cdrom" in part.opts or part.fstype == "":
            continue
        try:
            usage = psutil.disk_usage(part.mountpoint)
        except (PermissionError, OSError):
            continue
        result.append({
            "mountpoint": part.mountpoint,
            "percent": usage.percent,
            "used_gb": round(usage.used / GB, 1),
            "total_gb": round(usage.total / GB, 1),
        })
    return result


def battery_info():
    b = psutil.sensors_battery()
    if b is None:
        return None
    secs = b.secsleft
    unknown = secs in (psutil.POWER_TIME_UNKNOWN, psutil.POWER_TIME_UNLIMITED) or secs < 0
    return {
        "percent": round(b.percent),
        "plugged": bool(b.power_plugged),
        "minutes_left": None if unknown else round(secs / 60),
    }


def temperature_c():
    reader = getattr(psutil, "sensors_temperatures", None)
    if reader is None:
        return None   # psutil has no temperature support on Windows
    try:
        values = [t.current for group in reader().values() for t in group]
    except Exception:
        return None
    return round(max(values), 1) if values else None


def compute_alerts(snap, limits=None):
    lim = limits or LIMITS
    alerts = []

    def add(kind, level, message):
        alerts.append({"kind": kind, "level": level, "message": message})

    cpu = snap["cpu"]["percent"]
    if cpu >= lim["cpu"]:
        add("cpu", "critical" if cpu >= 97 else "warning", f"CPU is at {round(cpu)}%")

    ram = snap["memory"]["percent"]
    if ram >= lim["ram"]:
        add("ram", "critical" if ram >= 97 else "warning", f"RAM is at {round(ram)}%")

    for d in snap["disks"]:
        if d["percent"] >= lim["disk"]:
            level = "critical" if d["percent"] >= 97 else "warning"
            add("disk", level, f"Disk {d['mountpoint']} is {round(d['percent'])}% full")

    b = snap["battery"]
    if b is not None and not b["plugged"] and b["percent"] <= lim["battery"]:
        level = "critical" if b["percent"] <= 10 else "warning"
        add("battery", level, f"Battery is at {b['percent']}% and not charging")

    return alerts


def overview():
    snap = {
        "system": {"hostname": platform.node(), "os": platform.platform()},
        "cpu": cpu_info(),
        "memory": memory_info(),
        "disks": disks(),
        "battery": battery_info(),
        "temperature_c": temperature_c(),
        "uptime_seconds": int(time.time() - psutil.boot_time()),
        "process_count": len(psutil.pids()),
    }
    snap["alerts"] = compute_alerts(snap)
    return snap


def network():
    counters = psutil.net_io_counters()
    now = time.monotonic()
    with _net_lock:
        last = _net["t"]
        if last is None:                       # first call: only record a starting point
            _net.update(t=now, sent=counters.bytes_sent, recv=counters.bytes_recv)
            ready = False
        else:
            ready = True
            dt = now - last
            if dt >= 0.5:                      # calls closer than 0.5 s reuse the last speeds
                _net["up"] = max(0.0, (counters.bytes_sent - _net["sent"]) / dt)
                _net["down"] = max(0.0, (counters.bytes_recv - _net["recv"]) / dt)
                _net.update(t=now, sent=counters.bytes_sent, recv=counters.bytes_recv)
        return {
            "speeds_ready": ready,
            "up_bytes_per_s": round(_net["up"]),
            "down_bytes_per_s": round(_net["down"]),
            "total_sent_mb": round(counters.bytes_sent / MB),
            "total_received_mb": round(counters.bytes_recv / MB),
        }


def top_processes(sort="cpu", limit=10):
    cores = psutil.cpu_count(logical=True) or 1
    rows = []
    seen = set()
    with _proc_lock:
        for p in psutil.process_iter(["pid", "name"]):
            pid = p.info["pid"]
            if pid == 0:
                continue                       # "System Idle Process" always looks like 100% CPU
            seen.add(pid)
            proc = _procs.get(pid)
            if proc is None or not proc.is_running():
                _procs[pid] = p
                proc = p
                try:
                    p.cpu_percent(None)        # the first call only primes the counter
                except psutil.Error:
                    pass
                cpu = 0.0
            else:
                try:
                    cpu = proc.cpu_percent(None) / cores
                except psutil.Error:
                    cpu = 0.0
            try:
                mem = proc.memory_info().rss
            except psutil.Error:
                mem = 0
            rows.append({
                "pid": pid,
                "name": p.info.get("name") or "?",
                "cpu_percent": round(cpu, 1),
                "memory_mb": round(mem / MB, 1),
            })
        for pid in list(_procs):
            if pid not in seen:
                del _procs[pid]
    key = "cpu_percent" if sort == "cpu" else "memory_mb"
    rows.sort(key=lambda r: r[key], reverse=True)
    return rows[:limit]