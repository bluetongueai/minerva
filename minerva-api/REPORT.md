# Critical Bug Report: Bibliography Chunks Polluting RAG Context

## Problem Statement

User query: "What datasets are mentioned in the RAG papers?"

**Expected behavior**: Retrieve chunks discussing actual datasets (MS MARCO, Natural Questions, etc.)

**Actual behavior**: Retrieved pure bibliography sections (author names, paper titles, years) with zero semantic content about datasets.

## Evidence from Logs (app.log lines 227-285)

All 3 retrieved sources are bibliography chunks:
- `22a5b41a-0c57-4bc7-ab81-d23f7d6ce169_chunk_158`
- `22a5b41a-0c57-4bc7-ab81-d23f7d6ce169_summary_chunk_158`
- `96ff11df-9c2b-4544-b85e-eed34233b3dd_summary_chunk_32`

Content example:
```
[193] Ruochen Zhao, Hailin Chen, Weishi Wang, Fangkai Jiao, Xuan Long Do, Cheng-
wei Qin, Bosheng Ding, Xiaobao Guo, Minzhi Li, Xingxuan Li, et al. 2023. Re-
trieving multimodal information for augmented generation: A survey. arXiv
preprint arXiv:2303.10868 (2023).
[194] Wayne Xin Zhao, Kun Zhou, Junyi Li, Tianyi Tang, Xiaolei Wang, Yupeng Hou,
Yingqian Min, Beichen Zhang, Junjie Zhang, Zican Dong, et al. 2023. A survey
of large language models. arXiv preprint arXiv:2303.18223 (2023).
```

## Root Cause Analysis

### Why This Should NOT Happen in Semantic Search

**Semantic search operates in latent space:**
- Query "datasets mentioned in RAG papers" embeds as: *"information about data sources used in research"*
- Bibliography chunks embed as: *"bibliographic citations, author names, paper metadata"*
- **These are semantically orthogonal** - there is NO reason for cosine similarity to match them

### Actual Cause: Query Expansion + Graph Search Interaction

**From logs (lines 75-116):**

Query expansion generated 5 queries:
1. "datasets used in retrieval-augmented generation papers" (semantic)
2. "benchmark datasets for retrieval-augmented generation" (semantic)
3. "RAG papers dataset comparisons" (semantic)
4. **"retrieval-augmented generation datasets cited"** (citation) ← CLASSIFIED AS CITATION TYPE
5. "data sources for retrieval-augmented generation models" (concept)

**Query #4 triggered the failure cascade:**

1. Line 115: Classified as `QueryType.HYBRID` (citation query)
2. Line 173: Executed hybrid search (vector + graph)
3. Lines 183-191: Graph search found papers by concepts "retrieval", "augmented", "generation"
4. Line 191: Graph returned 5 papers
5. Lines 198-199: Vector search returned 12 results
6. Line 199: Fusion combined to 17 results → took top 6

**The problem**: Graph search finds papers matching concepts, then the vector search retrieves **whatever chunks** from those papers rank highest, INCLUDING bibliography chunks.

### Why Bibliography Chunks Ranked High

Looking at the fusion process:
- Graph found papers about "retrieval", "augmented", "generation"
- Vector search on those papers found chunks containing those terms frequently
- Bibliography chunks contain paper TITLES with "Retrieval", "Augmented", "Generation"
- These title mentions gave high keyword overlap despite zero semantic relevance

**The ranking is broken** - it's prioritizing keyword density over semantic meaning.

## The Broken Components

### 1. Query Expansion (src/search/query_expansion.py)

Generated query #4: "retrieval-augmented generation datasets cited"

This query semantically means "find citation lists" which DOES match bibliography sections. The LLM expanded poorly.

**Bad expansion logic**: Query is about CONTENT (datasets mentioned in papers) but expansion generated a CITATION query (datasets cited).

### 2. Hybrid Search Fusion (src/search/hybrid_search.py:663-696)

RRF fusion combines rankings from vector + graph without considering chunk semantics.

**Current RRF**: `score = sum(1/(k + rank))` across all sources

**Missing**: No semantic quality filter. Bibliography chunks with high keyword matches rank high despite being semantically garbage.

### 3. Query Classifier (src/search/hybrid_search.py:58-111)

Classified "retrieval-augmented generation datasets cited" as HYBRID/CITATION, triggering graph search.

**Should have**: Recognized "datasets cited" is still about CONTENT (dataset names) not GRAPH RELATIONSHIPS (citation networks).

### 4. Graph Search Document Retrieval (src/search/hybrid_search.py:637-661)

When graph finds a paper by concept, it retrieves ANY chunk from that paper via vector store.

**Problem at line 649**:
```python
doc = await self._get_document_from_graph(paper)
```

This gets a random chunk, not necessarily a RELEVANT chunk. Bibliography chunks are fair game.

### 5. Text Chunker Reference Filter (src/storage/text_chunker.py:200-224)

Reference filter EXISTS but with threshold 0.15.

**From code**:
```python
reference_density = (citation_markers * 10 + et_al_count * 5 +
                     year_patterns * 3 + arxiv_count * 5) / max(chunk_len, 1)

if reference_density > 0.15:
    # filter out
```

**Bibliography chunks have density ~0.08-0.12**, below threshold, so they pass through.

**BUT**: This is NOT the fix. Even if bibliography chunks were filtered out during chunking, the fundamental issue remains: the search/ranking system is broken and would just find other low-quality chunks.

## Why Previous "Fixes" Were Wrong

### Attempted Fix 1: Lower reference density threshold
**Wrong because**: This treats the symptom (bibliography chunks exist) not the disease (search/ranking retrieves them despite being semantically wrong). Also, lowering threshold would filter out legitimate content with inline citations.

### Attempted Fix 2: Add filter in chat service
**Wrong because**: Band-aid that hides the problem. The retrieval system should never return these chunks in the first place.

## Correct Fixes (Ordered by Impact)

### FIX 1: Exclude Bibliography Chunks from Vector Index (HIGHEST IMPACT)

**Location**: `src/storage/text_chunker.py:200-224`

**Current**: Filter logs message but chunks still get indexed

**Fix**: Mark bibliography chunks with metadata `is_bibliography: true` and exclude from indexing:

```python
if reference_density > 0.08:  # Lower threshold
    logger.debug(f"Marking as bibliography chunk (density={reference_density:.3f})")
    # Option A: Don't return bibliography chunks at all
    continue
    # Option B: Mark with metadata for downstream filtering
    chunk_metadata['is_bibliography'] = True
    chunk_metadata['reference_density'] = reference_density
```

Then in `src/storage/chromadb_store.py:search()`, filter results:
```python
# After search, before returning
filtered_results = [
    r for r in results
    if not r.document.metadata.get('is_bibliography', False)
]
```

### FIX 2: Improve Query Expansion to Avoid Bad Classifications

**Location**: `src/search/query_expansion.py:135-147`

**Problem**: LLM generates queries like "datasets cited" which trigger citation/graph search

**Fix**: Add constraint to expansion prompt:
```
Generate queries focused on CONTENT and INFORMATION about [topic],
not queries about CITATIONS, REFERENCES, or RELATIONSHIPS between papers.

Bad examples:
- "papers citing X"
- "datasets cited in papers"
- "references about Y"

Good examples:
- "datasets used for training"
- "benchmark datasets described in papers"
- "datasets mentioned for evaluation"
```

### FIX 3: Semantic Quality Scoring in Fusion

**Location**: `src/search/hybrid_search.py:663-696` (RRF fusion)

**Current**: Pure rank-based fusion, no semantic quality check

**Fix**: Add semantic validation before fusion:
```python
# Before fusion, filter out low-quality chunks
quality_filtered_vector = []
for doc_id, doc, score, rank in vector_results:
    # Check if chunk is substantive
    if self._is_substantive_chunk(doc):
        quality_filtered_vector.append((doc_id, doc, score, rank))
    else:
        logger.debug(f"Filtered low-quality chunk: {doc_id}")

# Then fuse
fused = self.fusion.reciprocal_rank_fusion([quality_filtered_vector, graph_ranking])
```

Where `_is_substantive_chunk()` checks:
- Not pure bibliography (reference density < 0.08)
- Contains narrative text (sentence count > 3)
- Not just tables/figures (check for descriptive text)

### FIX 4: Improve Graph → Vector Chunk Selection

**Location**: `src/search/hybrid_search.py:649`

**Current**: When graph finds a paper, retrieves random chunk

**Problem**:
```python
doc = await self._get_document_from_graph(paper)
```

This might get the bibliography chunk from that paper.

**Fix**: When graph identifies a paper, search for RELEVANT chunks from that paper:

```python
# Instead of getting random chunk, search within paper
paper_chunks = await self.vector_store.search(
    query_embedding=original_query_embedding,
    where={"parent_document_id": paper_id, "is_bibliography": False}
    n_results=3
)
# Take best chunk from that paper
doc = paper_chunks[0].document if paper_chunks else None
```

### FIX 5: Fix Query Classifier

**Location**: `src/search/hybrid_search.py:78-111`

**Current**: Classifies "datasets cited" as CITATION type

**Fix**: Distinguish between:
- Content queries mentioning citations: "datasets cited in papers" → SEMANTIC (user wants dataset NAMES)
- Relationship queries: "papers citing X" → RELATIONAL (user wants citation GRAPH)

Update classification:
```python
# Check if query is about content OF citations vs relationships
content_about_citations = any(word in query_lower for word in ['mentioned', 'described', 'used', 'discussed'])
if 'cited' in query_lower and content_about_citations:
    return QueryType.SEMANTIC  # They want content, not graph
elif has_relational:
    return QueryType.RELATIONAL  # They want graph relationships
```

## Recommended Action Plan

1. **Immediate fix (FIX 1)**: Add `is_bibliography` metadata during chunking and filter in search
   - Prevents bibliography chunks from ever reaching LLM context
   - Simple change, immediate impact
   - File: `src/storage/text_chunker.py` and `src/storage/chromadb_store.py`

2. **Short-term (FIX 2 + FIX 5)**: Improve query expansion and classification
   - Prevents bad queries from being generated
   - Prevents misclassification of semantic queries as citation queries
   - Files: `src/search/query_expansion.py` and `src/search/hybrid_search.py`

3. **Medium-term (FIX 3)**: Add semantic quality scoring to fusion
   - Belt-and-suspenders: even if bad chunks get through, fusion filters them
   - File: `src/search/hybrid_search.py`

4. **Long-term (FIX 4)**: Improve graph→vector chunk selection
   - When graph identifies relevant papers, ensure we get relevant chunks
   - File: `src/search/hybrid_search.py`

5. **After fixes**: Reprocess all documents with new chunking logic
   - Bibliography chunks need to be re-filtered with new threshold
   - Run: `uv run bin/reprocess-all`

## Testing After Fixes

Test queries that should NOT return bibliography:
- "What datasets are mentioned in the RAG papers?"
- "Which benchmarks were used in transformer papers?"
- "What evaluation metrics are common in NLP papers?"

Expected: Chunks discussing actual datasets/benchmarks/metrics, NOT citation lists.

## Files to Modify

1. `src/storage/text_chunker.py` - Lines 200-224 (reference filtering)
2. `src/storage/chromadb_store.py` - Search method (add metadata filter)
3. `src/search/query_expansion.py` - Lines 135-147 (expansion prompt)
4. `src/search/hybrid_search.py` - Lines 78-111 (classifier), 649 (graph chunk selection), 663-696 (fusion)

## Validation

After fixes, rerun the exact query and check logs for:
1. No bibliography chunks in retrieved results
2. Retrieved chunks contain actual dataset names (MS MARCO, Natural Questions, etc.)
3. LLM response accurately answers the question

---

**Note**: The system is using semantic search correctly - embeddings work fine. The problem is in the ORCHESTRATION layer (query expansion, classification, fusion) which is defeating the semantic search by injecting low-quality chunks through graph search bypass.
