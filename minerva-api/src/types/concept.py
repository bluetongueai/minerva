from typing import List, Optional
from pydantic import BaseModel, Field

class Concept(BaseModel):
    label: str
    description: str
    type: Optional[str] = None
    context: Optional[str] = None
    related_concepts: List[str] = Field(default_factory=list)
