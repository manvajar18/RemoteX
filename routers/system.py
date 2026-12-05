import psutil
from fastapi import APIRouter, Depends
from security.auth import verify_token

router = APIRouter(
    prefix="/system",
    tags=["System"],
    dependencies=[Depends(verify_token)],
)


@router.get("/stats")
def stats():
    battery = psutil.sensors_battery()
    return {
        "cpu_percent": psutil.cpu_percent(interval=0.3),
        "ram_percent": psutil.virtual_memory().percent,
        "disk_percent": psutil.disk_usage("C:\\").percent,
        "battery_percent": battery.percent if battery else None,
        "charging": battery.power_plugged if battery else None,
    }