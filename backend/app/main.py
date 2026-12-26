"""One process serves the REST API, the MCP server, Genie and the web app."""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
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


class SecurityHeaders:
    """Plain ASGI, so streamed replies are not held back."""

    HEADERS = {
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "Referrer-Policy": "strict-origin-when-cross-origin",
        "Strict-Transport-Security": "max-age=31536000",
        "Permissions-Policy": "microphone=(self), geolocation=(self), camera=()",
    }
    # Only our own files, plus OpenStreetMap for the location button.
    CSP = (
        "default-src 'self'; img-src 'self' data:; font-src 'self' data:; "
        "connect-src 'self' https://nominatim.openstreetmap.org; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
    )

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                headers = self.HEADERS
                if scope["path"] not in ("/docs", "/redoc"):  # The API docs load their page from a CDN.
                    headers = headers | {"Content-Security-Policy": self.CSP}
                message["headers"] = [*message["headers"], *((k.lower().encode(), v.encode()) for k, v in headers.items())]
            await send(message)

        await self.app(scope, receive, send_with_headers if scope["type"] == "http" else send)


# Any website may call us, so browser-based MCP clients work. That is safe because
# access needs a Bearer token, which browsers never attach by themselves.
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"], expose_headers=["Mcp-Session-Id"])
app.add_middleware(SecurityHeaders)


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
