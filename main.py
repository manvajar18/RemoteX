from fastapi import FastAPI, Depends
from config import DEVICE_NAME
from security.auth import verify_token
from routers import system

app = FastAPI(
    title="RemoteX API",
    description="Secure remote PC controller",
    version="1.0.0",
)

app.include_router(system.router)


@app.get("/")
def home():
    return {"project": "RemoteX", "status": "running"}


@app.get("/health")
def health():
    return {"status": "online", "device": DEVICE_NAME}


@app.get("/secure", dependencies=[Depends(verify_token)])
def secure_connection():
    return {"status": "authenticated", "message": "RemoteX connection successful"}