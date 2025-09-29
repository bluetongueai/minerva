"""Tool for retrieving citations for a paper from the knowledge graph."""

from typing import Dict, Any, Optional
from src.tools.tool import Tool, ToolResult, ToolParameter, ToolParameterType
from src.storage.arangodb_store import ArangoDBGraphStore
from src.logger import get_logger

logger = get_logger(__name__)


class GetCitationsTool(Tool):
    """
    Retrieve citations for a paper from the knowledge graph.

    This tool can retrieve both inbound citations (papers citing this paper)
    and outbound citations (papers this paper cites), enabling citation network
    exploration and relationship discovery.
    """

    def __init__(self, graph_store: Optional[ArangoDBGraphStore] = None):
        """
        Initialize the get citations tool.

        Args:
            graph_store: ArangoDB graph store instance
        """
        super().__init__(
            name="get_paper_citations",
            description=(
                "Retrieve citation information for a paper from the knowledge graph. "
                "Can get papers cited by this paper (outbound) or papers citing this paper (inbound). "
                "Use this to explore citation networks, find related papers, or understand paper influence."
            )
        )
        self.graph_store = graph_store

    def _build_parameters(self) -> Dict[str, ToolParameter]:
        """Build parameter definitions."""
        return {
            "paper_id": ToolParameter(
                name="paper_id",
                type=ToolParameterType.STRING,
                description="Unique identifier of the paper (document ID or ArXiv ID)",
                required=True,
                min_length=1
            ),
            "direction": ToolParameter(
                name="direction",
                type=ToolParameterType.STRING,
                description=(
                    "Citation direction: 'outbound' for papers cited by this paper, "
                    "'inbound' for papers citing this paper"
                ),
                required=False,
                default="outbound",
                enum=["outbound", "inbound"]
            ),
            "include_metadata": ToolParameter(
                name="include_metadata",
                type=ToolParameterType.BOOLEAN,
                description="Include full paper metadata in results",
                required=False,
                default=True
            )
        }

    async def execute(
        self,
        paper_id: str,
        direction: str = "outbound",
        include_metadata: bool = True,
        **kwargs
    ) -> ToolResult:
        """
        Execute the tool to retrieve citations.

        Args:
            paper_id: Paper identifier
            direction: Citation direction ('outbound' or 'inbound')
            include_metadata: Include paper metadata in results

        Returns:
            ToolResult with citation data
        """
        if not self.graph_store:
            return ToolResult(
                success=False,
                error="Graph store is not available. Knowledge graph features are disabled."
            )

        try:
            logger.info(f"Retrieving {direction} citations for paper: {paper_id}")

            # Get citations from graph
            citations = self.graph_store.get_citations_for_paper(paper_id, direction=direction)

            if not citations:
                return ToolResult(
                    success=True,
                    data={
                        "paper_id": paper_id,
                        "direction": direction,
                        "count": 0,
                        "citations": [],
                        "message": f"No {direction} citations found for this paper"
                    },
                    metadata={"direction": direction}
                )

            # Format results
            formatted_citations = []
            for citation in citations:
                if include_metadata:
                    # Include full metadata
                    formatted_citations.append({
                        "id": citation.get("_key"),
                        "arxiv_id": citation.get("arxiv_id"),
                        "title": citation.get("title"),
                        "authors": citation.get("authors", []),
                        "abstract": citation.get("abstract", "")[:200] + "..." if citation.get("abstract") else None,
                        "published_date": citation.get("published_date"),
                        "categories": citation.get("categories", [])
                    })
                else:
                    # Just IDs and titles
                    formatted_citations.append({
                        "id": citation.get("_key"),
                        "arxiv_id": citation.get("arxiv_id"),
                        "title": citation.get("title")
                    })

            logger.info(f"Found {len(citations)} {direction} citations")

            return ToolResult(
                success=True,
                data={
                    "paper_id": paper_id,
                    "direction": direction,
                    "count": len(citations),
                    "citations": formatted_citations
                },
                metadata={
                    "direction": direction,
                    "total_citations": len(citations)
                }
            )

        except Exception as e:
            logger.error(f"Error retrieving citations: {e}", exc_info=True)
            return ToolResult(
                success=False,
                error=f"Failed to retrieve citations: {str(e)}"
            )