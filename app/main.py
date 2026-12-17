from fastapi import FastAPI
from app.routers.sessions import router


app = FastAPI(title="分层agent")


app.include_router(router, prefix="/api/v2")
