from fastapi import FastAPI, Depends

import db
from config import DEVICE_NAME
from routers import system, pairing, control, screen, pc, assistant
from security.auth import verify_token

app = FastAPI(
    title="RemoteX API",
    description="Secure remote PC controller",
    version="1.0.0",
)

db.init_db()

app.include_router(system.router)
app.include_router(pairing.router)
app.include_router(control.router)
app.include_router(screen.router)
app.include_router(pc.router)
app.include_router(assistant.router)


@app.get("/")
def home():
    return {"project": "RemoteX", "status": "running"}


@app.get("/health")
def health():
    return {"status": "online", "device": DEVICE_NAME}


@app.get("/secure", dependencies=[Depends(verify_token)])
def secure_connection():
    return {"status": "authenticated", "message": "RemoteX connection successful"}