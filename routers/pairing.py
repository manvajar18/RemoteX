import secrets
import time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

import db
from config import MAX_PAIR_ATTEMPTS, PAIRING_CODE_TTL
from security.auth import hash_token, verify_admin

router = APIRouter(tags=["Pairing"])

# Only one active code at a time, kept in memory.
_state = {"code": None, "expires": 0.0, "attempts": 0}


class PairRequest(BaseModel):
    code: str = Field(min_length=6, max_length=6)
    device_name: str = Field(min_length=1, max_length=50)


@router.post("/pairing/code", dependencies=[Depends(verify_admin)])
def create_code():
    code = f"{secrets.randbelow(1_000_000):06d}"
    _state.update(code=code, expires=time.time() + PAIRING_CODE_TTL, attempts=0)
    print(f"\n*** RemoteX pairing code: {code} (valid {PAIRING_CODE_TTL // 60} min) ***\n")
    return {"code": code, "expires_in_seconds": PAIRING_CODE_TTL}


@router.post("/pair")
def pair(req: PairRequest):
    if _state["code"] is None or time.time() > _state["expires"]:
        _state["code"] = None
        raise HTTPException(
            status_code=400,
            detail="No active pairing code. Generate a new one on the laptop.",
        )

    if not secrets.compare_digest(req.code.encode(), _state["code"].encode()):
        _state["attempts"] += 1
        if _state["attempts"] >= MAX_PAIR_ATTEMPTS:
            _state["code"] = None
            raise HTTPException(
                status_code=429, detail="Too many wrong attempts. Code cancelled."
            )
        raise HTTPException(status_code=401, detail="Wrong pairing code")

    _state["code"] = None  # single use

    device_token = secrets.token_urlsafe(32)
    device_id = db.add_device(req.device_name.strip(), hash_token(device_token))
    return {
        "device_id": device_id,
        "device_name": req.device_name.strip(),
        "device_token": device_token,
    }


@router.get("/devices", dependencies=[Depends(verify_admin)])
def devices():
    return db.list_devices()


@router.delete("/devices/{device_id}", dependencies=[Depends(verify_admin)])
def revoke(device_id: int):
    if not db.revoke_device(device_id):
        raise HTTPException(status_code=404, detail="Device not found")
    return {"status": "revoked", "device_id": device_id}