import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

import ai_adapter
import backup
import config
import jobs
from routers import auth, clinical, desk, documents, imports, patients, portal, scans, system

MUTATING = {"POST", "PUT", "PATCH", "DELETE"}


@asynccontextmanager
async def lifespan(app: FastAPI):
    workers = []
    if config.RUN_WORKERS:
        await jobs.recover()
        workers = [
            asyncio.create_task(jobs.import_worker()),
            asyncio.create_task(jobs.scan_worker()),
            asyncio.create_task(backup.scheduler()),
        ]
    yield
    for task in workers:
        task.cancel()


app = FastAPI(title="Chatty clinic", lifespan=lifespan, docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Content-Type", "X-Chatty"],
)


@app.middleware("http")
async def guard(request: Request, call_next):
    # A custom header cannot be sent cross-site without a CORS preflight, so this blocks CSRF on cookie auth.
    if request.url.path.startswith("/api/") and request.method in MUTATING and request.headers.get("x-chatty") != "1":
        return JSONResponse({"detail": "Missing request header"}, status_code=403)
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Permissions-Policy", "camera=(self), microphone=(self), geolocation=()")
    return response


for module in (auth, patients, clinical, documents, desk, imports, scans, portal, system):
    app.include_router(module.router)


@app.get("/api/health")
async def health():
    return {"ok": True, "ai": config.ai_provider(), "speech": ai_adapter.enabled()}


DIST = config.FRONTEND_DIST.resolve()


@app.get("/{full_path:path}", include_in_schema=False)
async def spa(full_path: str):
    if full_path.startswith("api/") or not (DIST / "index.html").exists():
        return JSONResponse({"detail": "Not found"}, status_code=404)
    candidate = (DIST / full_path).resolve()
    if full_path and candidate.is_file() and DIST in candidate.parents:
        return FileResponse(candidate)
    return FileResponse(DIST / "index.html", headers={"Cache-Control": "no-cache"})


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="127.0.0.1", port=8888)
