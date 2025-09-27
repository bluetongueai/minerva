
@dataclass
class SearchResult:
    """Search result model."""

    document: Document
    distance: float
    score: Optional[float] = None
