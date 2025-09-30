"""
Query expansion and generation service for improved retrieval.

This module analyzes user queries and generates optimized search queries based on
likely paper content, research context, and available metadata. It uses LLM
reasoning to decompose complex questions into targeted retrieval queries.
"""

import asyncio
from dataclasses import dataclass
from typing import List, Optional, Dict, Any
from pathlib import Path

from src.clients.base_client import LLMClient
from src.logger import get_logger

logger = get_logger(__name__)

# Load prompt template
PROMPTS_DIR = Path(__file__).parent.parent / "prompts"
QUERY_EXPANSION_PROMPT_PATH = PROMPTS_DIR / "query_expansion_prompt.txt"

def load_query_expansion_prompt() -> str:
    """Load the query expansion prompt template."""
    if QUERY_EXPANSION_PROMPT_PATH.exists():
        return QUERY_EXPANSION_PROMPT_PATH.read_text()
    else:
        logger.warning(f"Query expansion prompt not found at {QUERY_EXPANSION_PROMPT_PATH}, using default")
        return """You are a research librarian helping to find relevant academic papers.
Given a user's question, generate 3-5 optimized search queries that will help find the most relevant papers.

User question: {user_query}

Respond in JSON format with 'queries' array containing objects with: query, weight, type, reasoning."""


@dataclass
class ExpandedQuery:
    """
    Represents an expanded/generated query for retrieval.

    Attributes:
        query: The generated query text
        weight: Importance weight (0-1)
        query_type: Type of query (semantic, citation, author, concept)
        reasoning: Explanation of why this query was generated
    """
    query: str
    weight: float
    query_type: str  # "semantic", "citation", "author", "concept", "dataset"
    reasoning: str


@dataclass
class QueryExpansionResult:
    """
    Result of query expansion containing multiple generated queries.

    Attributes:
        original_query: The original user query
        expanded_queries: List of generated queries
        metadata: Additional context about expansion
    """
    original_query: str
    expanded_queries: List[ExpandedQuery]
    metadata: Dict[str, Any]


# Load the prompt template at module initialization
QUERY_EXPANSION_PROMPT = load_query_expansion_prompt()


class QueryExpansionService:
    """
    Service for expanding and optimizing user queries for better retrieval.

    Uses LLM reasoning to understand user intent and generate targeted
    search queries that are more likely to find relevant papers.
    """

    def __init__(
        self,
        llm_client: Optional[LLMClient] = None,
        max_queries: int = 5,
        min_weight: float = 0.3,
        enabled: bool = True,
        model: str = "gpt-4o-mini"
    ):
        """
        Initialize query expansion service.

        Args:
            llm_client: LLM client for query generation (optional)
            max_queries: Maximum number of expanded queries to generate
            min_weight: Minimum weight threshold for including queries
            enabled: Whether expansion is enabled (can disable for testing)
            model: Model to use for query expansion (default: gpt-4o-mini)
        """
        self.llm_client = llm_client
        self.max_queries = max_queries
        self.min_weight = min_weight
        self.enabled = enabled
        self.model = model

        if not enabled:
            logger.info("Query expansion disabled")
        elif not llm_client:
            logger.warning("Query expansion initialized without LLM client - will use fallback expansion")
        else:
            logger.info(f"Query expansion enabled (max_queries={max_queries}, min_weight={min_weight}, model={model})")

    async def expand_query(
        self,
        user_query: str,
        context: Optional[Dict[str, Any]] = None
    ) -> QueryExpansionResult:
        """
        Expand a user query into multiple optimized search queries.

        Args:
            user_query: The original user query
            context: Optional context about the search (filters, previous results, etc.)

        Returns:
            QueryExpansionResult with generated queries
        """
        if not self.enabled:
            logger.debug("Query expansion disabled, returning original query")
            return self._fallback_expansion(user_query, context)

        if not self.llm_client:
            logger.debug("No LLM client available, using fallback expansion")
            return self._fallback_expansion(user_query, context)

        logger.info(f"Expanding query: {user_query[:100]}...")

        try:
            # Generate expanded queries using LLM
            expanded = await self._llm_expand(user_query, context)

            # Filter by weight threshold
            filtered_queries = [
                q for q in expanded.expanded_queries
                if q.weight >= self.min_weight
            ][:self.max_queries]

            logger.info(
                f"Generated {len(expanded.expanded_queries)} queries, "
                f"kept {len(filtered_queries)} above threshold {self.min_weight}"
            )

            return QueryExpansionResult(
                original_query=user_query,
                expanded_queries=filtered_queries,
                metadata={
                    **expanded.metadata,
                    "filtered_count": len(expanded.expanded_queries) - len(filtered_queries),
                    "method": "llm"
                }
            )

        except Exception as e:
            logger.error(f"Query expansion failed: {e}, falling back to simple expansion")
            return self._fallback_expansion(user_query, context)

    async def _llm_expand(
        self,
        user_query: str,
        context: Optional[Dict[str, Any]]
    ) -> QueryExpansionResult:
        """Use LLM to generate expanded queries."""
        # Build prompt
        prompt = QUERY_EXPANSION_PROMPT.format(user_query=user_query)

        if context:
            prompt += f"\n\nAdditional context: {context}"

        # Call LLM
        from src.types.llm.message import Message
        from src.config import CompletionConfig

        messages = [
            Message(role="system", content="You are a research librarian expert at formulating academic search queries."),
            Message(role="user", content=prompt)
        ]

        # Use configured model for query expansion
        completion_config = CompletionConfig(
            model=self.model,
            temperature=0.3,  # Lower temperature for more focused queries
            max_tokens=1000,
            response_format={"type": "json_object"}  # Request JSON response
        )

        response = await self.llm_client.complete(
            messages=messages,
            config=completion_config
        )

        # Parse response
        import json
        response_text = response.content
        response_data = json.loads(response_text)

        # Convert to ExpandedQuery objects
        expanded_queries = []
        for q in response_data.get("queries", []):
            expanded_queries.append(ExpandedQuery(
                query=q.get("query", ""),
                weight=float(q.get("weight", 0.5)),
                query_type=q.get("type", "semantic"),
                reasoning=q.get("reasoning", "")
            ))

        analysis = response_data.get("analysis", "")

        logger.debug(f"LLM analysis: {analysis}")
        for eq in expanded_queries:
            logger.debug(f"  - [{eq.query_type}] {eq.query} (weight: {eq.weight:.2f})")

        return QueryExpansionResult(
            original_query=user_query,
            expanded_queries=expanded_queries,
            metadata={
                "analysis": analysis,
                "method": "llm",
                "model": self.model
            }
        )

    def _fallback_expansion(
        self,
        user_query: str,
        context: Optional[Dict[str, Any]]
    ) -> QueryExpansionResult:
        """
        Simple rule-based query expansion as fallback.

        Generates basic variations of the query without LLM.
        """
        logger.debug("Using fallback query expansion")

        expanded_queries = [
            # Always include original query with high weight
            ExpandedQuery(
                query=user_query,
                weight=1.0,
                query_type="semantic",
                reasoning="Original user query"
            )
        ]

        # Simple heuristics for common patterns
        query_lower = user_query.lower()

        # If asking about a paper or author, try variations
        if "paper" in query_lower or "author" in query_lower:
            # Extract quoted strings or capitalized names
            import re
            quoted = re.findall(r'"([^"]+)"', user_query)
            quoted.extend(re.findall(r"'([^']+)'", user_query))

            for term in quoted:
                expanded_queries.append(ExpandedQuery(
                    query=term,
                    weight=0.8,
                    query_type="citation",
                    reasoning=f"Extracted term: {term}"
                ))

        # If asking "how" or "what", create a technical query
        if any(word in query_lower for word in ["how", "what", "why", "explain"]):
            # Extract key technical terms (3+ letters, not common words)
            import re
            common_words = {"the", "and", "for", "with", "about", "how", "what", "why", "does", "work"}
            words = re.findall(r'\b[a-z]{3,}\b', query_lower)
            technical_terms = [w for w in words if w not in common_words]

            if technical_terms:
                # Create query from technical terms
                tech_query = " ".join(technical_terms[:5])
                expanded_queries.append(ExpandedQuery(
                    query=tech_query,
                    weight=0.7,
                    query_type="concept",
                    reasoning="Extracted technical concepts"
                ))

        return QueryExpansionResult(
            original_query=user_query,
            expanded_queries=expanded_queries,
            metadata={"method": "fallback"}
        )

    async def expand_and_merge_results(
        self,
        user_query: str,
        search_func,
        context: Optional[Dict[str, Any]] = None,
        n_results: int = 10
    ):
        """
        Expand query, execute searches, and merge results.

        This is a convenience method that:
        1. Expands the query
        2. Executes search for each expanded query
        3. Merges and ranks results by weighted scores

        Args:
            user_query: Original user query
            search_func: Async function to execute searches (takes query, n_results)
            context: Optional search context
            n_results: Number of final results to return

        Returns:
            Merged and ranked search results
        """
        # Expand query
        expansion = await self.expand_query(user_query, context)

        if len(expansion.expanded_queries) == 1:
            # No expansion, just search with original
            logger.debug("No expansion performed, executing single search")
            return await search_func(expansion.original_query, n_results)

        # Execute searches in parallel for all expanded queries
        logger.info(f"Executing {len(expansion.expanded_queries)} parallel searches")

        search_tasks = []
        for eq in expansion.expanded_queries:
            # Request more results per query, will merge later
            task = search_func(eq.query, n_results * 2)
            search_tasks.append((eq, task))

        # Gather results
        all_results = []
        for eq, task in search_tasks:
            try:
                results = await task
                all_results.append((eq, results))
                logger.debug(f"Query '{eq.query[:50]}...' returned {len(results)} results")
            except Exception as e:
                logger.warning(f"Search failed for query '{eq.query}': {e}")

        # Merge results with weighted scoring
        merged = self._merge_weighted_results(all_results, n_results)

        logger.info(f"Merged {sum(len(r) for _, r in all_results)} results into {len(merged)} final results")

        return merged

    def _merge_weighted_results(
        self,
        query_results: List[tuple],
        n_results: int
    ) -> List[Any]:
        """
        Merge results from multiple queries using weighted scoring.

        Args:
            query_results: List of (ExpandedQuery, results) tuples
            n_results: Number of final results to return

        Returns:
            Merged and ranked results
        """
        # Score each unique document
        doc_scores = {}  # doc_id -> (max_weighted_score, result_object)

        for eq, results in query_results:
            for result in results:
                doc_id = result.document.id if hasattr(result, 'document') else result.get('document_id')
                base_score = result.score if hasattr(result, 'score') else result.get('score', 0.5)

                # Weighted score = base_score * query_weight
                weighted_score = base_score * eq.weight

                # Keep highest score for each document
                if doc_id not in doc_scores or weighted_score > doc_scores[doc_id][0]:
                    doc_scores[doc_id] = (weighted_score, result)

        # Sort by weighted score and return top N
        sorted_results = sorted(
            doc_scores.values(),
            key=lambda x: x[0],
            reverse=True
        )[:n_results]

        # Return just the result objects (without scores)
        return [result for _, result in sorted_results]
