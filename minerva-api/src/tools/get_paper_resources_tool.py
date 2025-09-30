"""Tool for retrieving paper resources (datasets, code repositories)."""

from typing import Dict, Any, Optional
from src.tools.tool import Tool, ToolResult, ToolParameter, ToolParameterType
from src.storage.arangodb_store import ArangoDBGraphStore
from src.logger import get_logger

logger = get_logger(__name__)


class GetPaperResourcesTool(Tool):
    """
    Retrieve datasets and code repositories associated with a paper.

    This tool provides comprehensive access to research artifacts:
    - Datasets used by the paper (with descriptions, URLs, licenses)
    - Source code repositories (GitHub, GitLab, etc.)
    - Dataset usage relationship types (uses, creates, evaluates_on)

    Useful for:
    - Finding implementations of research papers
    - Discovering datasets used in experiments
    - Tracking dataset adoption across papers
    - Locating reproducible research artifacts
    """

    def __init__(self, graph_store: Optional[ArangoDBGraphStore] = None):
        """
        Initialize the paper resources tool.

        Args:
            graph_store: ArangoDB graph store instance
        """
        super().__init__(
            name="get_paper_resources",
            description=(
                "Retrieve datasets and source code repositories associated with a paper. "
                "Shows what datasets were used, what code is available, and relationship types "
                "(uses, creates, evaluates_on). Use this to find reproducible research artifacts "
                "and understand the experimental setup of papers."
            )
        )
        self.graph_store = graph_store

    def _build_parameters(self) -> Dict[str, ToolParameter]:
        """Build parameter definitions."""
        return {
            "paper_id": ToolParameter(
                name="paper_id",
                type=ToolParameterType.STRING,
                description="Unique identifier of the paper",
                required=True,
                min_length=1
            ),
            "include_datasets": ToolParameter(
                name="include_datasets",
                type=ToolParameterType.BOOLEAN,
                description="Include datasets used by the paper",
                required=False,
                default=True
            ),
            "include_code": ToolParameter(
                name="include_code",
                type=ToolParameterType.BOOLEAN,
                description="Include source code repositories",
                required=False,
                default=True
            )
        }

    async def execute(
        self,
        paper_id: str,
        include_datasets: bool = True,
        include_code: bool = True,
        **kwargs
    ) -> ToolResult:
        """
        Execute the tool to retrieve paper resources.

        Args:
            paper_id: Paper identifier
            include_datasets: Include datasets in results
            include_code: Include code repositories in results

        Returns:
            ToolResult with paper resources
        """
        if not self.graph_store:
            return ToolResult(
                success=False,
                error="Graph store is not available. Knowledge graph features are disabled."
            )

        try:
            logger.info(f"Retrieving resources for paper: {paper_id}")

            # Strip _summary suffix if present (ChromaDB uses _summary, ArangoDB doesn't)
            graph_paper_id = paper_id.replace("_summary", "")

            datasets = []
            code_repos = []

            # Get datasets if requested
            if include_datasets:
                dataset_results = self.graph_store.get_paper_datasets(graph_paper_id, limit=50)
                for result in dataset_results:
                    dataset = result.get("dataset", {})
                    datasets.append({
                        "name": dataset.get("name"),
                        "description": dataset.get("description"),
                        "url": dataset.get("url"),
                        "license": dataset.get("license"),
                        "labeled": dataset.get("labeled"),
                        "relationship_type": result.get("relationship_type", "uses"),
                        "extraction_method": result.get("extraction_method")
                    })
                logger.debug(f"Found {len(datasets)} datasets")

            # Get code repositories if requested
            if include_code:
                code_results = self.graph_store.get_paper_code(graph_paper_id, limit=50)
                for code in code_results:
                    code_repos.append({
                        "url": code.get("url"),
                        "language": code.get("language"),
                        "description": code.get("description"),
                        "metadata": code.get("metadata", {})
                    })
                logger.debug(f"Found {len(code_repos)} code repositories")

            if not datasets and not code_repos:
                return ToolResult(
                    success=True,
                    data={
                        "paper_id": paper_id,
                        "dataset_count": 0,
                        "code_count": 0,
                        "datasets": [],
                        "code_repositories": [],
                        "message": "No datasets or code repositories found for this paper"
                    },
                    metadata={
                        "include_datasets": include_datasets,
                        "include_code": include_code
                    }
                )

            result_data = {
                "paper_id": paper_id,
                "dataset_count": len(datasets),
                "code_count": len(code_repos)
            }

            if include_datasets:
                result_data["datasets"] = datasets

            if include_code:
                result_data["code_repositories"] = code_repos

            # Build summary
            if datasets:
                dataset_relationships = {}
                for ds in datasets:
                    rel_type = ds.get("relationship_type", "uses")
                    dataset_relationships[rel_type] = dataset_relationships.get(rel_type, 0) + 1
                result_data["dataset_summary"] = {
                    "total": len(datasets),
                    "by_relationship": dataset_relationships
                }

            if code_repos:
                code_languages = {}
                for code in code_repos:
                    lang = code.get("language") or "unknown"
                    code_languages[lang] = code_languages.get(lang, 0) + 1
                result_data["code_summary"] = {
                    "total": len(code_repos),
                    "by_language": code_languages
                }

            logger.info(f"Retrieved {len(datasets)} datasets and {len(code_repos)} code repos")

            return ToolResult(
                success=True,
                data=result_data,
                metadata={
                    "include_datasets": include_datasets,
                    "include_code": include_code,
                    "dataset_count": len(datasets),
                    "code_count": len(code_repos)
                }
            )

        except Exception as e:
            logger.error(f"Error retrieving paper resources: {e}", exc_info=True)
            return ToolResult(
                success=False,
                error=f"Failed to retrieve paper resources: {str(e)}"
            )


class GetDatasetPapersTool(Tool):
    """
    Find papers that use a specific dataset.

    This tool enables dataset-centric discovery:
    - Find all papers using a particular dataset
    - Track dataset adoption and usage patterns
    - Discover related work through shared experimental setup

    Useful for:
    - Finding papers using benchmark datasets
    - Tracking dataset citations and usage
    - Discovering comparable experimental results
    - Understanding dataset impact in research
    """

    def __init__(self, graph_store: Optional[ArangoDBGraphStore] = None):
        """
        Initialize the dataset papers tool.

        Args:
            graph_store: ArangoDB graph store instance
        """
        super().__init__(
            name="get_papers_by_dataset",
            description=(
                "Find papers that use a specific dataset. "
                "Search by dataset name to discover all papers using that dataset. "
                "Use this to track dataset adoption, find comparable experiments, "
                "or discover related work through shared experimental setup."
            )
        )
        self.graph_store = graph_store

    def _build_parameters(self) -> Dict[str, ToolParameter]:
        """Build parameter definitions."""
        return {
            "dataset_name": ToolParameter(
                name="dataset_name",
                type=ToolParameterType.STRING,
                description=(
                    "Name of the dataset (e.g., 'ImageNet', 'COCO', 'MNIST'). "
                    "Case-insensitive search."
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
        dataset_name: str,
        limit: int = 20,
        include_abstract: bool = False,
        **kwargs
    ) -> ToolResult:
        """
        Execute the tool to find papers by dataset.

        Args:
            dataset_name: Dataset name to search for
            limit: Maximum number of results
            include_abstract: Include abstracts in results

        Returns:
            ToolResult with papers using the dataset
        """
        if not self.graph_store:
            return ToolResult(
                success=False,
                error="Graph store is not available. Knowledge graph features are disabled."
            )

        try:
            logger.info(f"Finding papers using dataset: {dataset_name}")

            # Get papers using this dataset
            papers = self.graph_store.get_papers_by_dataset(dataset_name, limit=limit)

            if not papers:
                return ToolResult(
                    success=True,
                    data={
                        "dataset_name": dataset_name,
                        "count": 0,
                        "papers": [],
                        "message": f"No papers found using dataset '{dataset_name}'"
                    },
                    metadata={"dataset_name": dataset_name}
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
                    abstract = paper.get("abstract", "")
                    paper_data["abstract"] = abstract if len(abstract) <= 300 else abstract[:300] + "..."

                formatted_papers.append(paper_data)

            logger.info(f"Found {len(formatted_papers)} papers using dataset '{dataset_name}'")

            return ToolResult(
                success=True,
                data={
                    "dataset_name": dataset_name,
                    "count": len(formatted_papers),
                    "papers": formatted_papers
                },
                metadata={
                    "dataset_name": dataset_name,
                    "paper_count": len(formatted_papers)
                }
            )

        except Exception as e:
            logger.error(f"Error finding papers by dataset: {e}", exc_info=True)
            return ToolResult(
                success=False,
                error=f"Failed to find papers by dataset: {str(e)}"
            )