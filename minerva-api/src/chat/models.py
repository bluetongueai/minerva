"""Pydantic models for chat/conversation functionality."""

from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field
from enum import Enum


class ConversationRole(str, Enum):
    """Conversation message roles."""
    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"


class ConversationMessage(BaseModel):
    """Individual conversation message."""

    role: ConversationRole = Field(..., description="Message role")
    content: str = Field(..., description="Message content")
    timestamp: Optional[datetime] = Field(None, description="Message timestamp")


class ConversationRequest(BaseModel):
    """Request model for conversation/chat."""

    messages: List[ConversationMessage] = Field(..., description="Conversation history")
    max_context_documents: int = Field(default=5, ge=1, le=20, description="Maximum documents to include in context")
    max_context_tokens: int = Field(default=3000, ge=100, le=10000, description="Maximum tokens for context")
    temperature: float = Field(default=0.7, ge=0.0, le=2.0, description="LLM temperature")
    model: Optional[str] = Field(None, description="LLM model to use")
    include_sources: bool = Field(default=True, description="Include source documents in response")
    stream: bool = Field(default=False, description="Stream the response")
    focus_document_id: Optional[str] = Field(None, description="Document ID to prioritize in search results (boosts relevance)")


class FilteredConversationRequest(ConversationRequest):
    """Request model for filtered conversation."""

    metadata_filter: Dict[str, Any] = Field(..., description="Metadata filters for context retrieval")


class PaperConversationRequest(ConversationRequest):
    """Request model for paper-specific conversation."""

    arxiv_id: str = Field(..., pattern=r"^\d{4}\.\d{4,5}$", description="ArXiv ID of the paper")


class SourceDocument(BaseModel):
    """Source document reference in conversation response."""

    document_id: str = Field(..., description="Document ID")
    content_snippet: str = Field(..., description="Relevant content snippet")
    metadata: Dict[str, Any] = Field(..., description="Document metadata")
    relevance_score: float = Field(..., description="Relevance score")


class ConversationResponse(BaseModel):
    """Response model for conversation."""

    response: str = Field(..., description="LLM response")
    sources: Optional[List[SourceDocument]] = Field(None, description="Source documents used")
    model_used: str = Field(..., description="LLM model used")
    tokens_used: Optional[Dict[str, int]] = Field(None, description="Token usage statistics")
    context_size: int = Field(..., description="Size of context in tokens")


class StreamingConversationChunk(BaseModel):
    """Streaming response chunk for conversation."""

    delta: str = Field(..., description="Response delta text")
    finished: bool = Field(default=False, description="Whether streaming is finished")
    sources: Optional[List[SourceDocument]] = Field(None, description="Sources (sent in final chunk)")
    tokens_used: Optional[Dict[str, int]] = Field(None, description="Token usage (sent in final chunk)")


