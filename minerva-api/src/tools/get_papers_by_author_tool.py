"""Tool for finding papers by author in the knowledge graph."""

from typing import Dict, Any, Optional
from src.tools.tool import Tool, ToolResult, ToolParameter, ToolParameterType
from src.storage.arangodb_store import ArangoDBGraphStore
from src.logger import get_logger

logger = get_logger(__name__)


class GetPapersByAuthorTool(Tool):
    """
    Find all papers by a specific author in the knowledge graph.

    This tool queries the graph database to find papers connected to an author node
    through authorship edges. Useful for:
    - Finding all works by a researcher
    - Analyzing an author's research focus
    - Discovering author collaborations
    - Tracking research evolution over time
    """

    def __init__(self, graph_store: Optional[ArangoDBGraphStore] = None):
        """
        Initialize the papers by author tool.

        Args:
            graph_store: ArangoDB graph store instance
        """
        super().__init__(
            name="get_papers_by_author",
            description=(
                "Find all papers by a specific author in the knowledge graph. "
                "Returns papers connected to the author through authorship relationships. "
                "Use this to explore an author's body of work, research interests, or publication history."
            )
        )
        self.graph_store = graph_store

    def _build_parameters(self) -> Dict[str, ToolParameter]:
        """Build parameter definitions."""
        return {
            "author_name": ToolParameter(
                name="author_name",
                type=ToolParameterType.STRING,
                description=(
                    "Name of the author to search for. Can be full name or partial match. "
                    "Case-insensitive."
                ),
                required=True,
                min_length=1
            ),
            "limit": ToolParameter(
                name="limit",
                type=ToolParameterType.INTEGER,
                description="Maximum number of papers to return",
                required=False,
                default=20,
                min_value=1,
                max_value=100
            ),
            "sort_by": ToolParameter(
                name="sort_by",
                type=ToolParameterType.STRING,
                description="Sort papers by 'date' (newest first) or 'title' (alphabetical)",
                required=False,
                default="date",
                enum=["date", "title"]
            ),
            "include_abstract": ToolParameter(
                name="include_abstract",
                type=ToolParameterType.BOOLEAN,
                description="Include paper abstracts in results",
                required=False,
                default=False
            )
        }

    async def execute(
        self,
        author_name: str,
        limit: int = 20,
        sort_by: str = "date",
        include_abstract: bool = False,
        **kwargs
    ) -> ToolResult:
        """
        Execute the tool to find papers by author.

        Args:
            author_name: Name of the author
            limit: Maximum number of results
            sort_by: Sort order ('date' or 'title')
            include_abstract: Include abstracts in results

        Returns:
            ToolResult with author's papers
        """
        if not self.graph_store:
            return ToolResult(
                success=False,
                error="Graph store is not available. Knowledge graph features are disabled."
            )

        try:
            logger.info(f"Finding papers by author: {author_name}")

            # Get papers from graph
            papers = self.graph_store.get_papers_by_author(author_name)

            if not papers:
                return ToolResult(
                    success=True,
                    data={
                        "author_name": author_name,
                        "count": 0,
                        "papers": [],
                        "message": f"No papers found for author '{author_name}'"
                    },
                    metadata={"author_name": author_name}
                )

            # Format results
            formatted_papers = []
            for paper in papers:
                paper_data = {
                    "id": paper.get("_key"),
                    "arxiv_id": paper.get("arxiv_id"),
                    "title": paper.get("title"),
                    "authors": paper.get("authors", []),
                    "published_date": paper.get("published_date"),
                    "categories": paper.get("categories", [])
                }

                if include_abstract:
                    abstract = paper.get("abstract") or ""
                    paper_data["abstract"] = abstract if len(abstract) <= 300 else abstract[:300] + "..."

                formatted_papers.append(paper_data)

            # Sort papers
            if sort_by == "date":
                # Sort by published date (newest first)
                formatted_papers.sort(
                    key=lambda x: x.get("published_date") or "",
                    reverse=True
                )
            else:  # sort_by == "title"
                # Sort by title alphabetically
                formatted_papers.sort(
                    key=lambda x: x.get("title") or ""
                )

            # Apply limit
            formatted_papers = formatted_papers[:limit]

            logger.info(f"Found {len(papers)} papers by {author_name} (returning {len(formatted_papers)})")

            return ToolResult(
                success=True,
                data={
                    "author_name": author_name,
                    "total_found": len(papers),
                    "count": len(formatted_papers),
                    "papers": formatted_papers,
                    "search_parameters": {
                        "limit": limit,
                        "sort_by": sort_by
                    }
                },
                metadata={
                    "author_name": author_name,
                    "total_papers": len(papers),
                    "returned_papers": len(formatted_papers)
                }
            )

        except Exception as e:
            logger.error(f"Error finding papers by author: {e}", exc_info=True)
            return ToolResult(
                success=False,
                error=f"Failed to find papers by author: {str(e)}"
            )