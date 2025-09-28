
from dataclasses import dataclass
from typing import Optional

from src.types.document import Document


@dataclass
class SearchResult:
    """Search result model."""

    document: Document
    distance: float
    score: Optional[float] = None
