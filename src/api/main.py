"""FastAPI application main module."""

import logging
import warnings
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
import uvicorn

from src.api.routes import routers
from src.api.models import ErrorResponse
from src.config import get_config
from src.logger import get_logger

# Suppress multiprocessing resource tracker warnings from uvicorn's watchfiles in dev
warnings.filterwarnings("ignore", message=".*resource_tracker.*leaked semaphore.*")

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application lifecycle."""
    logger.info("Starting Minerva API")
    config = get_config()
    logger.info(f"Environment: {config.environment}")
    logger.info(f"API running on {config.api.host}:{config.api.port}")

    yield

    logger.info("Shutting down Minerva API")

    # Clean up ChromaDB resources to prevent semaphore leaks
    try:
        from src.api.dependencies import get_chromadb_store
        # Access the cached singleton if it exists
        if get_chromadb_store.cache_info().currsize > 0:
            store = get_chromadb_store.__wrapped__()
            store.close()
    except Exception as e:
        logger.warning(f"Error during ChromaDB cleanup: {e}")


def create_app() -> FastAPI:
    """Create and configure FastAPI application."""
    config = get_config()

    app = FastAPI(
        title="Minerva API",
        description="REST API for document storage, management, and conversational RAG",
        version="1.0.0",
        lifespan=lifespan,
        debug=config.debug,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json"
    )

    # Configure CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.api.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID"]
    )

    # Add compression middleware
    app.add_middleware(GZipMiddleware, minimum_size=1000)

    # Add request ID middleware
    @app.middleware("http")
    async def add_request_id(request: Request, call_next):
        import uuid
        request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        return response

    # Add logging middleware
    @app.middleware("http")
    async def log_requests(request: Request, call_next):
        logger.debug(f"Request: {request.method} {request.url.path}")
        response = await call_next(request)
        logger.debug(f"Response: {response.status_code}")
        return response

    # Global exception handler
    @app.exception_handler(Exception)
    async def global_exception_handler(request: Request, exc: Exception):
        logger.error(f"Unhandled exception: {exc}", exc_info=True)
        request_id = getattr(request.state, "request_id", None)

        return JSONResponse(
            status_code=500,
            content=ErrorResponse(
                error="InternalServerError",
                message="An unexpected error occurred",
                request_id=request_id
            ).dict()
        )

    # Register routers
    for router in routers:
        app.include_router(router)

    # Root endpoint
    @app.get("/")
    async def root():
        """Root endpoint with API information."""
        return {
            "name": "Minerva API",
            "version": "1.0.0",
            "description": "REST API for document storage and conversational RAG",
            "documentation": {
                "swagger": "/docs",
                "redoc": "/redoc",
                "openapi": "/openapi.json"
            },
            "endpoints": {
                "health": "/api/health",
                "documents": "/api/documents",
                "chat": "/api/chat"
            }
        }

    return app


app = create_app()


def main():
    """Run the application using uvicorn."""
    config = get_config()

    # Configure logging
    log_config = {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {
            "default": {
                "format": config.logging.format
            },
        },
        "handlers": {
            "default": {
                "formatter": "default",
                "class": "logging.StreamHandler",
                "stream": "ext://sys.stdout",
            },
        },
        "root": {
            "level": config.logging.level,
            "handlers": ["default"],
        },
    }

    # Run server
    uvicorn.run(
        "src.api.main:app",
        host=config.api.host,
        port=config.api.port,
        reload=config.api.reload,
        log_config=log_config
    )
