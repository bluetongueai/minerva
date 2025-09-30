"""Tool registry for managing and accessing tools."""

from typing import Dict, List, Optional, Type
from src.tools.tool import Tool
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
from src.tools.get_concept_graph_tool import GetConceptGraphTool
from src.tools.get_paper_resources_tool import GetPaperResourcesTool, GetDatasetPapersTool
from src.tools.fetch_paper_tool import FetchPaperTool
from src.tools.web_search_tool import WebSearchTool
from src.types.data_repository import DataRepository
from src.clients.base_client import LLMClient
from src.storage.pdf_storage import PDFStorage
from src.config import get_config
from src.logger import get_logger

logger = get_logger(__name__)


class ToolRegistry:
    """Registry for managing available tools."""

    def __init__(
        self,
        repository: DataRepository,
        graph_store=None,
        llm_client: Optional[LLMClient] = None,
        pdf_storage: Optional[PDFStorage] = None,
        pipeline=None,
        hybrid_search_service=None
    ):
        """
        Initialize tool registry.

        Args:
            repository: ChromaDB repository instance
            graph_store: Optional ArangoDB graph store for graph-based tools
            llm_client: Optional LLM client for tools that need embeddings
            pdf_storage: Optional PDF storage for tools that fetch papers
            pipeline: Optional processing pipeline for FetchPaperTool
            hybrid_search_service: Optional HybridSearchService for search tools
        """
        self.repository = repository
        self.graph_store = graph_store
        self.llm_client = llm_client
        self.pdf_storage = pdf_storage
        self.pipeline = pipeline
        self.hybrid_search_service = hybrid_search_service
        self._tools: Dict[str, Tool] = {}
        self._initialize_tools()

    def _initialize_tools(self):
        """Initialize all available tools."""
        # Core document tools
        tools_to_register = [
            SearchTool(
                repository=self.repository,
                hybrid_search_service=self.hybrid_search_service
            ),
            GetDocumentTool(self.repository),
            ListDocumentsTool(self.repository),
            MetadataSearchTool(self.repository),
            UpdateDocumentTool(self.repository),
            WebSearchTool(),
        ]

        # Graph tools
        if self.graph_store:
            tools_to_register.extend([
                GetCitationsTool(self.graph_store),
                GetRelatedPapersTool(self.graph_store),
                FindCitationPathTool(self.graph_store),
                GetPapersByAuthorTool(self.graph_store),
                GetConceptPapersTool(self.graph_store),
                GetConceptGraphTool(self.graph_store),
                GetPaperResourcesTool(self.graph_store),
                GetDatasetPapersTool(self.graph_store),
            ])

        # Fetch paper tool
        if self.llm_client and self.pipeline:
            tools_to_register.append(FetchPaperTool(
                repository=self.repository,
                llm_client=self.llm_client,
                pipeline=self.pipeline,
                pdf_storage=self.pdf_storage
            ))

        for tool in tools_to_register:
            self.register_tool(tool)

        logger.info(f"Initialized {len(self._tools)} tools")

    def register_tool(self, tool: Tool):
        """
        Register a tool in the registry.

        Args:
            tool: Tool instance to register
        """
        if tool.name in self._tools:
            logger.warning(f"Tool '{tool.name}' already registered, overwriting")

        self._tools[tool.name] = tool
        logger.debug(f"Registered tool: {tool.name}")

    def unregister_tool(self, name: str) -> bool:
        """
        Unregister a tool from the registry.

        Args:
            name: Name of the tool to unregister

        Returns:
            True if tool was unregistered, False if not found
        """
        if name in self._tools:
            del self._tools[name]
            logger.debug(f"Unregistered tool: {name}")
            return True
        return False

    def get_tool(self, name: str) -> Optional[Tool]:
        """
        Get a tool by name.

        Args:
            name: Tool name

        Returns:
            Tool instance or None if not found
        """
        return self._tools.get(name)

    def list_tools(self) -> List[str]:
        """
        List all registered tool names.

        Returns:
            List of tool names
        """
        return list(self._tools.keys())

    def get_all_tools(self) -> Dict[str, Tool]:
        """
        Get all registered tools.

        Returns:
            Dictionary of tool name to tool instance
        """
        return self._tools.copy()

    def get_tool_schemas(self) -> List[Dict]:
        """
        Get JSON schemas for all tools.

        Returns:
            List of tool schemas
        """
        schemas = []
        for tool in self._tools.values():
            schemas.append(tool.get_schema())
        return schemas

    def get_tool_descriptions(self) -> Dict[str, str]:
        """
        Get descriptions for all tools.

        Returns:
            Dictionary of tool name to description
        """
        return {
            name: tool.description
            for name, tool in self._tools.items()
        }

    async def execute_tool(self, name: str, **kwargs):
        """
        Execute a tool by name.

        Args:
            name: Tool name
            **kwargs: Tool parameters

        Returns:
            ToolResult from execution

        Raises:
            ValueError: If tool not found
        """
        tool = self.get_tool(name)
        if not tool:
            raise ValueError(f"Tool '{name}' not found in registry")

        return await tool.run(**kwargs)

    def __repr__(self) -> str:
        """String representation."""
        return f"ToolRegistry(tools={len(self._tools)})"

    def __contains__(self, name: str) -> bool:
        """Check if tool is registered."""
        return name in self._tools

    def __len__(self) -> int:
        """Get number of registered tools."""
        return len(self._tools)
