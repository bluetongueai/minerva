from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, ConfigDict


class CompletionResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str = Field(..., description="Unique identifier for the completion")
    model: str = Field(..., description="Model used for generation")
    content: Optional[str] = Field(None, description="Generated content")
    role: str = Field("assistant", description="Role of the response")
    finish_reason: Optional[str] = Field(None, description="Reason for completion termination")
    usage: Optional[Dict[str, int]] = Field(None, description="Token usage statistics")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Additional metadata")
    tool_calls: Optional[List[Dict[str, Any]]] = Field(None, description="Tool calls made by the model")
