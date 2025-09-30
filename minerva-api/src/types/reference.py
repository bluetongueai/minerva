from typing import List, Optional
from pydantic import BaseModel, Field

class Reference(BaseModel):
    title: str
    authors: List[str] = Field(default_factory=list)
    year: Optional[int] = None
    venue: Optional[str] = None
    arxiv_id: Optional[str] = None
    doi: Optional[str] = None
    url: Optional[str] = None
    source_paper_id: Optional[str] = None  # ID of the paper that cites this reference
