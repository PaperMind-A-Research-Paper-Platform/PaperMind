import json
import math
import re
from collections import Counter
from pathlib import Path

from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever
from pydantic import PrivateAttr

TOKEN_RE = re.compile(r"[a-z0-9]+")
CHROMA_DIRECTORY = "chroma"
COLLECTION_NAME = "papermind_chunks"


def tokenize(text):
    return TOKEN_RE.findall(text.lower())


class BM25:
    """Okapi BM25 scoring retained for exact keyword matching."""

    def __init__(self, docs, k1=1.5, b=0.75):
        self.k1, self.b = k1, b
        self.tf = [Counter(tokenize(d)) for d in docs]
        self.len = [sum(t.values()) for t in self.tf]
        self.avg = sum(self.len) / max(len(docs), 1)
        df = Counter(w for t in self.tf for w in t)
        n = len(docs)
        self.idf = {
            w: math.log(1 + (n - f + 0.5) / (f + 0.5))
            for w, f in df.items()
        }

    def scores(self, query):
        out = [0.0] * len(self.tf)
        for word in tokenize(query):
            if word not in self.idf:
                continue
            for i, term_frequencies in enumerate(self.tf):
                frequency = term_frequencies.get(word, 0)
                if frequency:
                    denominator = frequency + self.k1 * (
                        1 - self.b + self.b * self.len[i] / self.avg
                    )
                    out[i] += (
                        self.idf[word]
                        * frequency
                        * (self.k1 + 1)
                        / denominator
                    )
        return out


class BM25LangChainRetriever(BaseRetriever):
    """Expose the project's BM25 ranking through LangChain's retriever API."""

    documents: list[Document]
    k: int = 5
    k1: float = 1.5
    b: float = 0.75
    _bm25: BM25 = PrivateAttr()

    def model_post_init(self, context):
        self._bm25 = BM25(
            [document.page_content for document in self.documents],
            k1=self.k1,
            b=self.b,
        )

    def _get_relevant_documents(self, query, *, run_manager):
        scores = self._bm25.scores(query)
        ranked_positions = sorted(
            range(len(self.documents)), key=lambda position: -scores[position]
        )[: self.k]
        results = []
        for rank, position in enumerate(ranked_positions, start=1):
            source = self.documents[position]
            results.append(
                Document(
                    page_content=source.page_content,
                    metadata={
                        **source.metadata,
                        "bm25_score": float(scores[position]),
                        "bm25_rank": rank,
                    },
                )
            )
        return results


def _chunk_document(chunk):
    """Convert a normalized PaperMind chunk into LangChain's Document type."""
    return Document(
        id=chunk["chunk_id"],
        page_content=chunk["embedding_text"],
        metadata={
            "chunk_id": chunk["chunk_id"],
            "document_id": str(chunk.get("document_id", "")),
            "type": chunk["type"],
        },
    )


class VectorIndex:
    """LangChain Chroma vector store plus a LangChain BM25 retriever."""

    def __init__(self, chunks, vector_store):
        self.chunks = chunks
        self.vector_store = vector_store
        self.chunk_positions = {
            chunk["chunk_id"]: position
            for position, chunk in enumerate(chunks)
        }
        self.bm25_retriever = BM25LangChainRetriever(
            documents=[_chunk_document(chunk) for chunk in chunks],
            k=max(len(chunks), 1),
        )

    def close(self):
        """Release the persistent Chroma client and its open database files."""
        self.vector_store._client.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()

    @staticmethod
    def _open_vector_store(directory, embedder, create=False):
        from langchain_chroma import Chroma

        chroma_path = Path(directory) / CHROMA_DIRECTORY
        chroma_path.mkdir(parents=True, exist_ok=True)
        store = Chroma(
            collection_name=COLLECTION_NAME,
            embedding_function=embedder,
            persist_directory=str(chroma_path),
            collection_metadata={"hnsw:space": "cosine"},
        )
        try:
            if create:
                existing_ids = store.get().get("ids", [])
                if existing_ids:
                    store.delete(ids=existing_ids)
        except Exception:
            store._client.close()
            raise
        return store

    @classmethod
    def create(cls, chunks, embedder, directory):
        """Persist chunk Documents and their embeddings with LangChain Chroma."""
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)

        chunk_ids = [chunk["chunk_id"] for chunk in chunks]
        if len(chunk_ids) != len(set(chunk_ids)):
            raise ValueError("Chunk IDs must be unique within an index.")

        (directory / "chunks.json").write_text(
            json.dumps(chunks, ensure_ascii=False), encoding="utf-8"
        )

        vector_store = cls._open_vector_store(
            directory, embedder, create=True
        )
        try:
            if chunks:
                vector_store.add_documents(
                    documents=[_chunk_document(chunk) for chunk in chunks],
                    ids=chunk_ids,
                )
            return cls(chunks, vector_store)
        except Exception:
            vector_store._client.close()
            raise

    @classmethod
    def load(cls, directory, embedder):
        directory = Path(directory)
        chunks = json.loads(
            (directory / "chunks.json").read_text(encoding="utf-8")
        )
        vector_store = cls._open_vector_store(directory, embedder)
        try:
            return cls(chunks, vector_store)
        except Exception:
            vector_store._client.close()
            raise

    def search(self, query, k=5, mode="hybrid", exclude_types=("reference",),
               rrf_k=60):
        """Search through LangChain vector/BM25 retrievers and fuse their ranks."""
        if k < 1:
            raise ValueError("k must be greater than zero.")
        if mode not in {"dense", "bm25", "hybrid"}:
            raise ValueError("mode must be 'dense', 'bm25', or 'hybrid'.")

        excluded = set(exclude_types)
        allowed = [
            position
            for position, chunk in enumerate(self.chunks)
            if chunk["type"] not in excluded
        ]
        if not allowed:
            return []

        sparse_scores = {}
        bm25_ranks = {}
        bm25_documents = self.bm25_retriever.invoke(query)
        for document in bm25_documents:
            position = self.chunk_positions.get(document.metadata["chunk_id"])
            if position is not None:
                sparse_scores[position] = document.metadata["bm25_score"]
                bm25_ranks[position] = document.metadata["bm25_rank"]
        bm25_order = sorted(
            allowed,
            key=lambda position: -sparse_scores.get(position, 0.0),
        )
        bm25_ranks = {
            position: rank
            for rank, position in enumerate(bm25_order, start=1)
        }

        dense_scores = {}
        dense_ranks = {}
        if mode != "bm25":
            candidate_count = k if mode == "dense" else max(k * 10, 50)
            where = {"type": {"$nin": list(excluded)}} if excluded else None
            dense_results = self.vector_store.similarity_search_with_score(
                query,
                k=min(candidate_count, len(allowed)),
                filter=where,
            )
            for rank, (document, distance) in enumerate(dense_results, start=1):
                chunk_id = document.metadata.get("chunk_id") or document.id
                position = self.chunk_positions.get(chunk_id)
                if position is not None:
                    dense_ranks[position] = rank
                    dense_scores[position] = 1.0 - float(distance)

        if mode == "dense":
            candidates = set(dense_ranks)
        elif mode == "bm25":
            candidates = set(bm25_order[:k])
        else:
            lexical_limit = max(k * 10, 50)
            candidates = set(dense_ranks)
            candidates.update(
                position
                for position in bm25_order[:lexical_limit]
                if sparse_scores.get(position, 0.0) > 0
            )

        results = []
        for position in sorted(candidates):
            dense_rank = dense_ranks.get(position)
            bm25_rank = bm25_ranks.get(position)
            sparse_score = sparse_scores.get(position, 0.0)

            if mode == "dense":
                score = dense_scores[position]
            elif mode == "bm25":
                score = sparse_score
            else:
                score = (
                    1 / (rrf_k + dense_rank)
                    if dense_rank is not None
                    else 0.0
                )
                if sparse_score > 0 and bm25_rank is not None:
                    score += 1 / (rrf_k + bm25_rank)

            results.append({
                "chunk": self.chunks[position],
                "score": float(score),
                "dense": dense_scores.get(position),
                "bm25": float(sparse_score),
                "dense_rank": dense_rank,
                "bm25_rank": bm25_rank,
            })

        results.sort(key=lambda result: -result["score"])
        return results[:k]
