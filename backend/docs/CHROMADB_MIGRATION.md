# ChromaDB indexing in PaperMind

The backend creates one persistent ChromaDB index for each uploaded document,
under `backend/data/{document_id}/index/chroma/`. The index uses the
`papermind_chunks` collection and cosine distance.

During processing, `BAAI/bge-small-en-v1.5` creates vectors from each chunk's
`embedding_text`. ChromaDB stores each vector, its chunk ID, the embedding text,
and basic metadata. A neighboring `chunks.json` file stores the full chunk
records so the retriever can return content and source metadata.

At question time, dense vector search and local BM25 keyword search can be used
separately or combined. Hybrid mode combines their rankings with reciprocal
rank fusion. Each document has its own index, so a question searches only the
selected paper.
