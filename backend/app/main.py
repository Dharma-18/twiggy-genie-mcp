"""One process serves the REST API, the MCP server, Genie and the web app."""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from .api import router
from .chat import router as chat_router
from .config import ROOT
from .errors import ServiceError
from .mcp_server import RequireBearer, mcp, mcp_app
from .seed import init_db
from .voice import router as voice_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    async with mcp.session_manager.run():
        yield


app = FastAPI(title="Twiggy Commerce API", version="1.0.0", lifespan=lifespan)
app.include_router(router)
app.include_router(chat_router)
app.include_router(voice_router)
app.router.routes.extend(mcp_app.routes)  # Adds /mcp
app.add_middleware(RequireBearer)


@app.exception_handler(ServiceError)
async def service_error(request: Request, error: ServiceError):
    return JSONResponse({"error": {"code": error.code, "message": error.message}}, status_code=error.status)


@app.get("/healthz")
def healthz():
    """For uptime checks. Leaves the database alone so Neon can sleep."""
    return {"ok": True}


# Last, so it only gets paths nothing else handles. Missing in development, where Vite serves the page.
if (ROOT / "frontend/dist").is_dir():
    app.mount("/", StaticFiles(directory=ROOT / "frontend/dist", html=True))
