import asyncio
import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .admin.routes import router as admin_router
from .api.user import router as user_router
from .config import ROOT, settings
from .database import init_db
from .errors import AppError
from .workers.scheduler import broadcast_loop, scheduler_loop

log = logging.getLogger("app")
FRONT = ROOT / "frontend"


@asynccontextmanager
async def lifespan(app: FastAPI):
    if os.environ.get("AUTO_CREATE_DB", "1") == "1":
        init_db()
    tasks = []
    if os.environ.get("RUN_WORKERS", "1") == "1":
        tasks += [asyncio.create_task(scheduler_loop()), asyncio.create_task(broadcast_loop())]
    if settings.EMBED_BOT and settings.MAIN_BOT_TOKEN and os.environ.get("RUN_WORKERS", "1") == "1":
        from .bot.main import run_polling
        tasks.append(asyncio.create_task(run_polling()))
    yield
    for t in tasks:
        t.cancel()


app = FastAPI(title="Bot Factory", lifespan=lifespan, docs_url="/api/docs" if settings.DEV_MODE else None, redoc_url=None)


@app.exception_handler(AppError)
async def app_error(_: Request, e: AppError):
    return JSONResponse({"detail": e.message}, status_code=e.status)


@app.middleware("http")
async def headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Referrer-Policy"] = "same-origin"
    if request.url.path.startswith("/api"):
        resp.headers["Cache-Control"] = "no-store"
    return resp


app.include_router(user_router)
app.include_router(admin_router)
app.mount("/static", StaticFiles(directory=FRONT), name="static")


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(FRONT / "public" / "index.html", headers={"Cache-Control": "no-cache"})


@app.get("/admin", include_in_schema=False)
def admin_page():
    return FileResponse(FRONT / "public" / "admin.html", headers={"Cache-Control": "no-cache"})
