from fastapi import APIRouter, Depends, HTTPException, status
from typing import Annotated
from src.storage.chromadb_store import ChromaDBStore
from src.storage.embedder import DocumentEmbedder
from src.types.llm.client import LLMClient
from src.config import AppConfig
from src.api.dependencies import get_chromadb_store, get_llm_client, get_document_embedder, get_app_config, get_request_context, RequestContext
from src.chat.service import ConversationService
from src.chat.models import ConversationRequest, ConversationResponse, FilteredConversationRequest
from src.logger import get_logger

logger = get_logger(__name__)

# Create routers
chat_router = APIRouter(prefix="/api/chat", tags=["conversation"])

# Conversation endpoints
@chat_router.post("/", response_model=ConversationResponse)
async def chat_with_index(
    request: ConversationRequest,
    store: Annotated[ChromaDBStore, Depends(get_chromadb_store)],
    llm_client: Annotated[LLMClient, Depends(get_llm_client)],
    embedder: Annotated[DocumentEmbedder, Depends(get_document_embedder)],
    config: Annotated[AppConfig, Depends(get_app_config)],
    context: Annotated[RequestContext, Depends(get_request_context)]
):
    """Chat with the entire document index."""
    logger.info(f"Chat with index - Request ID: {context.request_id}")

    service = ConversationService(store, llm_client, embedder, config)

    try:
        response, sources, tokens = await service.chat_with_index(request)

        return ConversationResponse(
            response=response,
            sources=sources if request.include_sources else None,
            model_used=request.model or config.llm.completion.model,
            tokens_used=tokens,
            context_size=tokens.get("context_tokens", 0)
        )
    except Exception as e:
        logger.error(f"Chat failed: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@chat_router.post("/filtered", response_model=ConversationResponse)
async def chat_with_filters(
    request: FilteredConversationRequest,
    store: Annotated[ChromaDBStore, Depends(get_chromadb_store)],
    llm_client: Annotated[LLMClient, Depends(get_llm_client)],
    embedder: Annotated[DocumentEmbedder, Depends(get_document_embedder)],
    config: Annotated[AppConfig, Depends(get_app_config)]
):
    """Chat with filtered subset of documents."""
    service = ConversationService(store, llm_client, embedder, config)

    try:
        response, sources, tokens = await service.chat_with_index(
            request,
            metadata_filter=request.metadata_filter
        )

        return ConversationResponse(
            response=response,
            sources=sources if request.include_sources else None,
            model_used=request.model or config.llm.completion.model,
            tokens_used=tokens,
            context_size=tokens.get("context_tokens", 0)
        )
    except Exception as e:
        logger.error(f"Filtered chat failed: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@chat_router.post("/paper/{arxiv_id}", response_model=ConversationResponse)
async def chat_with_paper(
    arxiv_id: str,
    request: ConversationRequest,
    store: Annotated[ChromaDBStore, Depends(get_chromadb_store)],
    llm_client: Annotated[LLMClient, Depends(get_llm_client)],
    embedder: Annotated[DocumentEmbedder, Depends(get_document_embedder)],
    config: Annotated[AppConfig, Depends(get_app_config)]
):
    """Chat about a specific paper."""
    service = ConversationService(store, llm_client, embedder, config)

    try:
        response, sources, tokens = await service.chat_with_paper(arxiv_id, request)

        return ConversationResponse(
            response=response,
            sources=sources if request.include_sources else None,
            model_used=request.model or config.llm.completion.model,
            tokens_used=tokens,
            context_size=tokens.get("context_tokens", 0)
        )
    except Exception as e:
        logger.error(f"Paper chat failed: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )
