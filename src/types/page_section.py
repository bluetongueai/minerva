from typing import Optional, Tuple, List
from dataclasses import dataclass


@dataclass
class PageSection:
    """Represents a section of text from a PDF page."""
    text: str
    page_num: int
    bbox: Optional[Tuple[float, float, float, float]] = None
    font_size: Optional[float] = None
    font_name: Optional[str] = None
    section_type: str = "body"
