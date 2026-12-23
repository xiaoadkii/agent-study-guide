from fastapi import FastAPI, Request
from app.routers.sessions import router
from contextlib import asynccontextmanager
import httpx



@asynccontextmanager
async def lifespan(app: FastAPI):
    async with httpx.AsyncClient(timeout=httpx.Timeout(30, connect=5)) as client:
        app.state.http = client
        yield


# def get_http(request: Request) -> httpx.AsyncClient:
#     return request.app.state.http

app = FastAPI(title="分层agent", lifespan=lifespan)


app.include_router(router, prefix="/api/v2")
