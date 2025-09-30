from pydantic import BaseModel, Field
from typing import Optional

class Entity(BaseModel):
    name: str
    description: str
    type: str
    context: Optional[str] = Field(default=None, description="Context in which the entity is mentioned")

