from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, ConfigDict, field_validator


class ToolCall(BaseModel):
    """Represents a tool call made by the assistant."""
    model_config = ConfigDict(extra="allow")

    id: str = Field(..., description="Unique identifier for this tool call")
    type: str = Field(default="function", description="Type of tool call")
    function: Dict[str, Any] = Field(..., description="Function details including name and arguments")


class Message(BaseModel):
    model_config = ConfigDict(extra="allow")

    role: str = Field(..., description="Role of the message sender")
    content: Optional[str] = Field(None, description="Content of the message")
    name: Optional[str] = Field(None, description="Optional name of the sender")
    tool_calls: Optional[List[ToolCall]] = Field(None, description="Tool calls made by the assistant")
    tool_call_id: Optional[str] = Field(None, description="ID of the tool call this message is responding to")

    @field_validator("role")
    @classmethod
    def validate_role(cls, v: str) -> str:
        valid_roles = {"system", "user", "assistant", "function", "tool"}
        if v not in valid_roles:
            raise ValueError(f"Role must be one of {valid_roles}")
        return v
