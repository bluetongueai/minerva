"""Tools module for agent-based interactions with ChromaDB and ArangoDB."""

from src.tools.tool import Tool, ToolResult, ToolParameter, ToolParameterType
from src.tools.search_tool import SearchTool
from src.tools.get_document_tool import GetDocumentTool
from src.tools.list_documents_tool import ListDocumentsTool
from src.tools.metadata_search_tool import MetadataSearchTool
from src.tools.update_document_tool import UpdateDocumentTool
from src.tools.get_citations_tool import GetCitationsTool
from src.tools.get_related_papers_tool import GetRelatedPapersTool
from src.tools.find_citation_path_tool import FindCitationPathTool
from src.tools.get_papers_by_author_tool import GetPapersByAuthorTool
from src.tools.get_concept_papers_tool import GetConceptPapersTool
from src.tools.fetch_paper_tool import FetchPaperTool
from src.tools.web_search_tool import WebSearchTool
from src.tools.tool_registry import ToolRegistry

__all__ = [
    "Tool",
    "ToolResult",
    "ToolParameter",
    "ToolParameterType",
    "SearchTool",
    "GetDocumentTool",
    "ListDocumentsTool",
    "MetadataSearchTool",
    "UpdateDocumentTool",
    "GetCitationsTool",
    "GetRelatedPapersTool",
    "FindCitationPathTool",
    "GetPapersByAuthorTool",
    "GetConceptPapersTool",
    "FetchPaperTool",
    "WebSearchTool",
    "ToolRegistry",
]