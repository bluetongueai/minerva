"""Tool for finding citation paths between papers."""

from typing import Dict, Any, Optional, List
from src.tools.tool import Tool, ToolResult, ToolParameter, ToolParameterType
from src.storage.arangodb_store import ArangoDBGraphStore
from src.logger import get_logger

logger = get_logger(__name__)


class FindCitationPathTool(Tool):
    """
    Find citation paths connecting two papers in the knowledge graph.

    This tool performs graph traversal to discover how two papers are connected
    through citation relationships. It can reveal:
    - Direct citations
    - Citation chains (A cites B, B cites C, etc.)
    - Influence pathways between research areas
    - Historical development of ideas

    Returns all paths up to a specified maximum depth.
    """

    def __init__(self, graph_store: Optional[ArangoDBGraphStore] = None):
        """
        Initialize the citation path tool.

        Args:
            graph_store: ArangoDB graph store instance
        """
        super().__init__(
            name="find_citation_path",
            description=(
                "Find citation paths connecting two papers in the knowledge graph. "
                "Discovers how papers are related through citation chains, revealing "
                "influence pathways and idea development. Returns all paths up to max depth. "
                "Use this to understand connections between papers or trace research lineage."
            )
        )
        self.graph_store = graph_store

    def _build_parameters(self) -> Dict[str, ToolParameter]:
        """Build parameter definitions."""
        return {
            "from_paper_id": ToolParameter(
                name="from_paper_id",
                type=ToolParameterType.STRING,
                description="Identifier of the source paper",
                required=True,
                min_length=1
            ),
            "to_paper_id": ToolParameter(
                name="to_paper_id",
                type=ToolParameterType.STRING,
                description="Identifier of the target paper",
                required=True,
                min_length=1
            ),
            "max_depth": ToolParameter(
                name="max_depth",
                type=ToolParameterType.INTEGER,
                description="Maximum path length to search (1-5 hops)",
                required=False,
                default=3,
                min_value=1,
                max_value=5
            ),
            "include_paper_details": ToolParameter(
                name="include_paper_details",
                type=ToolParameterType.BOOLEAN,
                description="Include full paper details for each node in the path",
                required=False,
                default=True
            )
        }

    def _format_path(self, path: List[Dict[str, Any]], include_details: bool) -> List[Dict[str, Any]]:
        """Format a citation path for output."""
        formatted_path = []

        for idx, paper in enumerate(path):
            if include_details:
                formatted_path.append({
                    "step": idx,
                    "id": paper.get("_key"),
                    "arxiv_id": paper.get("arxiv_id"),
                    "title": paper.get("title"),
                    "authors": paper.get("authors", []),
                    "published_date": paper.get("published_date"),
                    "abstract": (paper.get("abstract", "")[:150] + "...") if paper.get("abstract") else None
                })
            else:
                formatted_path.append({
                    "step": idx,
                    "id": paper.get("_key"),
                    "arxiv_id": paper.get("arxiv_id"),
                    "title": paper.get("title")
                })

        return formatted_path

    async def execute(
        self,
        from_paper_id: str,
        to_paper_id: str,
        max_depth: int = 3,
        include_paper_details: bool = True,
        **kwargs
    ) -> ToolResult:
        """
        Execute the tool to find citation paths.

        Args:
            from_paper_id: Source paper identifier
            to_paper_id: Target paper identifier
            max_depth: Maximum path length
            include_paper_details: Include full paper details in results

        Returns:
            ToolResult with found citation paths
        """
        if not self.graph_store:
            return ToolResult(
                success=False,
                error="Graph store is not available. Knowledge graph features are disabled."
            )

        try:
            logger.info(f"Finding citation paths from {from_paper_id} to {to_paper_id} (max_depth={max_depth})")

            # Find paths in the graph
            paths = self.graph_store.find_citation_path(
                from_paper_id=from_paper_id,
                to_paper_id=to_paper_id,
                max_depth=max_depth
            )

            if not paths:
                return ToolResult(
                    success=True,
                    data={
                        "from_paper_id": from_paper_id,
                        "to_paper_id": to_paper_id,
                        "path_count": 0,
                        "paths": [],
                        "message": f"No citation paths found within {max_depth} hops"
                    },
                    metadata={
                        "max_depth": max_depth,
                        "connected": False
                    }
                )

            # Format all paths
            formatted_paths = []
            for path in paths:
                formatted_path = self._format_path(path, include_paper_details)
                formatted_paths.append({
                    "length": len(formatted_path),
                    "papers": formatted_path
                })

            # Sort by path length (shortest first)
            formatted_paths.sort(key=lambda x: x["length"])

            logger.info(f"Found {len(paths)} citation paths")

            return ToolResult(
                success=True,
                data={
                    "from_paper_id": from_paper_id,
                    "to_paper_id": to_paper_id,
                    "path_count": len(formatted_paths),
                    "shortest_path_length": formatted_paths[0]["length"] if formatted_paths else 0,
                    "paths": formatted_paths,
                    "search_parameters": {
                        "max_depth": max_depth
                    }
                },
                metadata={
                    "max_depth": max_depth,
                    "connected": True,
                    "path_count": len(formatted_paths)
                }
            )

        except Exception as e:
            logger.error(f"Error finding citation path: {e}", exc_info=True)
            return ToolResult(
                success=False,
                error=f"Failed to find citation path: {str(e)}"
            )