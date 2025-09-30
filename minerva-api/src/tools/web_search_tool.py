"""Web search tool for querying SearXNG."""

from typing import Any, Dict, List, Optional
import httpx
from src.tools.tool import Tool, ToolResult, ToolParameter, ToolParameterType
from src.logger import get_logger
from src.config import get_config

logger = get_logger(__name__)


class WebSearchTool(Tool):
    """Search the web using SearXNG metasearch engine."""

    def __init__(
        self,
        searxng_url: Optional[str] = None,
        name: str = "web_search"
    ):
        """
        Initialize web search tool.

        Args:
            searxng_url: SearXNG server URL (defaults to config value)
            name: Tool name
        """
        super().__init__(
            name=name,
            description="Search the web for information using SearXNG. Returns relevant web search results including titles, URLs, and content snippets."
        )
        config = get_config()
        self.searxng_url = searxng_url or config.searx.url

    def _build_parameters(self) -> Dict[str, ToolParameter]:
        """Define web search tool parameters."""
        return {
            "query": ToolParameter(
                name="query",
                type=ToolParameterType.STRING,
                description="Search query text to find relevant web pages",
                required=True,
                min_length=1,
                max_length=500
            ),
            "categories": ToolParameter(
                name="categories",
                type=ToolParameterType.STRING,
                description="Comma-separated search categories (e.g., 'general', 'science', 'news')",
                required=False,
                default="general"
            ),
            "language": ToolParameter(
                name="language",
                type=ToolParameterType.STRING,
                description="Language code for search results (e.g., 'en', 'auto')",
                required=False,
                default="auto"
            ),
            "time_range": ToolParameter(
                name="time_range",
                type=ToolParameterType.STRING,
                description="Time range filter: 'day', 'week', 'month', 'year', or empty for all time",
                required=False,
                default=None,
                enum=["day", "week", "month", "year", None]
            ),
            "pageno": ToolParameter(
                name="pageno",
                type=ToolParameterType.INTEGER,
                description="Page number for pagination",
                required=False,
                default=1,
                min_value=1,
                max_value=10
            )
        }

    async def execute(
        self,
        query: str,
        categories: str = "general",
        language: str = "auto",
        time_range: Optional[str] = None,
        pageno: int = 1
    ) -> ToolResult:
        """
        Execute web search query.

        Args:
            query: Search query text
            categories: Comma-separated category list
            language: Language code for results
            time_range: Time range filter
            pageno: Page number

        Returns:
            ToolResult with search results
        """
        try:
            logger.debug(f"Web searching for: {query[:100]}...")

            # Build search parameters
            params = {
                "q": query,
                "categories": categories,
                "language": language,
                "format": "json",
                "pageno": pageno
            }

            if time_range:
                params["time_range"] = time_range

            # Perform search request
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.get(
                    f"{self.searxng_url}/search",
                    params=params
                )
                response.raise_for_status()
                search_data = response.json()

            # Extract results
            results = search_data.get("results", [])

            # Format results for output
            formatted_results = []
            for i, result in enumerate(results[:20]):  # Limit to 20 results
                formatted_result = {
                    "rank": i + 1,
                    "title": result.get("title", ""),
                    "url": result.get("url", ""),
                    "content": result.get("content", ""),
                    "engine": result.get("engine", ""),
                    "score": result.get("score", 0),
                    "category": result.get("category", ""),
                    "publishedDate": result.get("publishedDate", None)
                }
                formatted_results.append(formatted_result)

            # Extract suggestions if available
            suggestions = search_data.get("suggestions", [])

            logger.info(f"Found {len(formatted_results)} web results for query")

            return ToolResult(
                success=True,
                data=formatted_results,
                metadata={
                    "total_results": len(formatted_results),
                    "query": query,
                    "categories": categories,
                    "language": language,
                    "time_range": time_range,
                    "page": pageno,
                    "suggestions": suggestions,
                    "number_of_results": search_data.get("number_of_results", 0),
                    "infoboxes": search_data.get("infoboxes", [])
                }
            )

        except httpx.HTTPStatusError as e:
            logger.error(f"SearXNG HTTP error: {e.response.status_code} - {e.response.text}")
            return ToolResult(
                success=False,
                error=f"SearXNG HTTP error: {e.response.status_code}",
                metadata={"query": query, "searxng_url": self.searxng_url}
            )
        except httpx.RequestError as e:
            logger.error(f"SearXNG request failed: {str(e)}")
            return ToolResult(
                success=False,
                error=f"Failed to connect to SearXNG: {str(e)}",
                metadata={"query": query, "searxng_url": self.searxng_url}
            )
        except Exception as e:
            logger.error(f"Web search failed: {str(e)}")
            return ToolResult(
                success=False,
                error=f"Web search failed: {str(e)}",
                metadata={"query": query}
            )