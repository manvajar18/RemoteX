from fastapi import APIRouter, Depends, Query

import monitor
from security.auth import verify_token

router = APIRouter(prefix="/pc", tags=["PC Health"], dependencies=[Depends(verify_token)])


@router.get("/overview")
def overview():
    return monitor.overview()


@router.get("/alerts")
def alerts():
    return {"alerts": monitor.overview()["alerts"]}


@router.get("/network")
def network():
    return monitor.network()


@router.get("/processes")
def processes(
    sort: str = Query("cpu", pattern="^(cpu|memory)$"),
    limit: int = Query(10, ge=1, le=25),
):
    return {"sort": sort, "processes": monitor.top_processes(sort, limit)}