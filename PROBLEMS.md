1. Can only chat with a single paper. Should be chat with index by default, with a weighting to the currently viewed paper.
2. Too much formatting is lost on text extraction - in-text citations are lost. These need to be preserved through the text extraction and extracted with the analysis.
3. We want a dynamic url that will accept an arxiv paper id in the url (eg: /api/arxiv/<id>) that will, if the paper overview for that paper is missing from the chromadb store, fetch the paper and ingest it through the default pipeline. It should then redirect back to the main index.
4. The UI is not reactive. The RAG agent can fetch a paper but it doesn't appear in the UI until the page is refreshed.
