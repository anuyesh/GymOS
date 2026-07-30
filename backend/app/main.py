import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core.config import settings

# Importing the models package registers every model on Base.metadata,
# which Alembic autogenerate and create_all rely on.
from app import models  # noqa: F401
from app.api.v1.router import api_router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
)
logger = logging.getLogger(__name__)

app = FastAPI(title=settings.APP_NAME)

# ── CORS ────────────────────────────────────────────────────────────────────
# IMPORTANT: CORSMiddleware must be added BEFORE the exception handlers below.
# The @app.exception_handler decorator converts unhandled exceptions into a
# JSONResponse, which then flows back through CORSMiddleware so the browser
# always receives the Access-Control-Allow-Origin header — even on 500s.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_origin_regex=settings.BACKEND_CORS_ORIGIN_REGEX or None,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Global exception handler ────────────────────────────────────────────────
# Without this, an unhandled exception is caught by Starlette's
# ServerErrorMiddleware (outermost) which returns a plain 500 that has already
# bypassed CORSMiddleware → browser sees "CORS error" instead of the real 500.
@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled exception on %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error", "code": "INTERNAL_ERROR"},
    )

app.include_router(api_router, prefix=settings.API_V1_PREFIX)


@app.get("/health")
async def health_check() -> dict[str, str]:
    return {"status": "ok"}
