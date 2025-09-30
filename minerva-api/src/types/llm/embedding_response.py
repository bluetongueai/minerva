from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, ConfigDict


class EmbeddingResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")

    embeddings: List[List[float]] = Field(..., description="Generated embeddings")
    model: str = Field(..., description="Model used for embedding")
    usage: Optional[Dict[str, int]] = Field(None, description="Token usage statistics")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Additional metadata")
