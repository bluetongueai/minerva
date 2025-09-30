"""Tool for finding related papers through graph traversal."""

from typing import Dict, Any, Optional
from src.tools.tool import Tool, ToolResult, ToolParameter, ToolParameterType
from src.storage.arangodb_store import ArangoDBGraphStore
from src.logger import get_logger

logger = get_logger(__name__)


class GetRelatedPapersTool(Tool):
    """
    Find papers related through citation patterns in the knowledge graph.

    This tool uses graph traversal to find papers related through:
    - Co-citation (papers cited together by similar papers)
    - Bibliographic coupling (papers citing similar works)
    - Multi-hop citation relationships

    Results are ranked by relevance based on the number of shared connections.
    """

    def __init__(self, graph_store: Optional[ArangoDBGraphStore] = None):
        """
        Initialize the related papers tool.

        Args:
            graph_store: ArangoDB graph store instance
        """
        super().__init__(
            name="get_related_papers",
            description=(
                "Find papers related to a given paper through citation network analysis. "
                "Uses graph traversal to discover papers with similar citation patterns "
                "(co-citation and bibliographic coupling). Results are ranked by relevance. "
                "Use this to discover papers on similar topics or complementary research."
            )
        )
        self.graph_store = graph_store

    def _build_parameters(self) -> Dict[str, ToolParameter]:
        """Build parameter definitions."""
        return {
            "paper_id": ToolParameter(
                name="paper_id",
                type=ToolParameterType.STRING,
                description="Unique identifier of the source paper",
                required=True,
                min_length=1
            ),
            "max_depth": ToolParameter(
                name="max_depth",
                type=ToolParameterType.INTEGER,
                description="Maximum traversal depth in the citation graph (1-5 hops)",
                required=False,
                default=2,
                min_value=1,
                max_value=5
            ),
            "limit": ToolParameter(
                name="limit",
                type=ToolParameterType.INTEGER,
                description="Maximum number of related papers to return",
                required=False,
                default=10,
                min_value=1,
                max_value=50
            ),
            "min_relevance": ToolParameter(
                name="min_relevance",
                type=ToolParameterType.INTEGER,
                description="Minimum relevance score (shared connections) for results",
                required=False,
                default=1,
                min_value=1
            )
        }

    async def execute(
        self,
        paper_id: str,
        max_depth: int = 2,
        limit: int = 10,
        min_relevance: int = 1,
        **kwargs
    ) -> ToolResult:
        """
        Execute the tool to find related papers.

        Args:
            paper_id: Source paper identifier
            max_depth: Maximum graph traversal depth
            limit: Maximum number of results
            min_relevance: Minimum relevance score threshold

        Returns:
            ToolResult with related papers ranked by relevance
        """
        if not self.graph_store:
            return ToolResult(
                success=False,
                error="Graph store is not available. Knowledge graph features are disabled."
            )

        try:
            logger.info(f"Finding related papers for: {paper_id} (depth={max_depth}, limit={limit})")

            # Get related papers from graph
            results = self.graph_store.get_related_papers(
                paper_id=paper_id,
                max_depth=max_depth,
                limit=limit
            )

            if not results:
                return ToolResult(
                    success=True,
                    data={
                        "paper_id": paper_id,
                        "count": 0,
                        "related_papers": [],
                        "message": "No related papers found through citation analysis"
                    },
                    metadata={
                        "max_depth": max_depth,
                        "limit": limit
                    }
                )

            # Filter by relevance and format results
            formatted_papers = []
            for result in results:
                relevance = result.get("relevance", 0)

                # Skip if below relevance threshold
                if relevance < min_relevance:
                    continue

                paper = result.get("paper", {})
                formatted_papers.append({
                    "id": paper.get("_key"),
                    "arxiv_id": paper.get("arxiv_id"),
                    "title": paper.get("title"),
                    "authors": paper.get("authors", []),
                    "abstract": (paper.get("abstract", "")[:200] + "...") if paper.get("abstract") else None,
                    "published_date": paper.get("published_date"),
                    "categories": paper.get("categories", []),
                    "relevance_score": relevance,
                    "shared_connections": relevance  # Number of common citation connections
                })

            # Sort by relevance (already sorted from AQL query, but ensure)
            formatted_papers.sort(key=lambda x: x["relevance_score"], reverse=True)

            logger.info(f"Found {len(formatted_papers)} related papers (after relevance filter)")

            return ToolResult(
                success=True,
                data={
                    "paper_id": paper_id,
                    "count": len(formatted_papers),
                    "related_papers": formatted_papers,
                    "search_parameters": {
                        "max_depth": max_depth,
                        "limit": limit,
                        "min_relevance": min_relevance
                    }
                },
                metadata={
                    "max_depth": max_depth,
                    "total_found": len(formatted_papers)
                }
            )

        except Exception as e:
            logger.error(f"Error finding related papers: {e}", exc_info=True)
            return ToolResult(
                success=False,
                error=f"Failed to find related papers: {str(e)}"
            )