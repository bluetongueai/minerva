from fastapi import APIRouter, Depends
from typing import Annotated
from src.storage.chromadb_store import ChromaDBStore
from src.types.llm.client import LLMClient
from src.api.dependencies import get_chromadb_store, get_llm_client, get_app_config
from src.api.models import HealthResponse
from src.config import AppConfig
from src.logger import get_logger

logger = get_logger(__name__)
health_router = APIRouter(prefix="/api", tags=["health"])


@health_router.get("/health", response_model=HealthResponse)
async def health_check(
    store: Annotated[ChromaDBStore, Depends(get_chromadb_store)],
    llm_client: Annotated[LLMClient, Depends(get_llm_client)],
    config: Annotated[AppConfig, Depends(get_app_config)]
):
    """Check health status of the API and its dependencies."""
    try:
        # Check ChromaDB
        doc_count = store.count()
        chromadb_status = "healthy"
    except Exception as e:
        logger.error(f"ChromaDB health check failed: {e}")
        chromadb_status = "unhealthy"
        doc_count = 0

    try:
        # Check LLM service using configured completion model
        llm_healthy = await llm_client.health_check(model=config.llm.completion.model)
        llm_status = "healthy" if llm_healthy else "unhealthy"
    except Exception as e:
        logger.error(f"LLM health check failed: {e}")
        llm_status = "unhealthy"

    return HealthResponse(
        status="healthy" if chromadb_status == "healthy" and llm_status == "healthy" else "degraded",
        version="1.0.0",
        chromadb_status=chromadb_status,
        llm_status=llm_status,
        document_count=doc_count
    )
