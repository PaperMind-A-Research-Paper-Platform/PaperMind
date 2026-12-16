import tempfile
import unittest

from langchain_core.embeddings import Embeddings

from backend.pipeline.rag.index import VectorIndex


class TestEmbeddings(Embeddings):
    def _embed(self, text):
        lowered = text.lower()
        if "attention" in lowered or "old" in lowered:
            return [1.0, 0.0]
        return [0.0, 1.0]

    def embed_documents(self, texts):
        return [self._embed(text) for text in texts]

    def embed_query(self, text):
        return self._embed(text)


def make_chunk(chunk_id, text, chunk_type="text"):
    return {
        "chunk_id": chunk_id,
        "document_id": "test-document",
        "type": chunk_type,
        "content": text,
        "embedding_text": text,
        "metadata": {"page": 1},
    }


class VectorIndexTests(unittest.TestCase):
    def test_chroma_index_persists_and_returns_dense_hits(self):
        chunks = [
            make_chunk("chunk-a", "attention mechanism"),
            make_chunk("chunk-b", "recurrent network"),
        ]
        with tempfile.TemporaryDirectory() as directory:
            with VectorIndex.create(chunks, TestEmbeddings(), directory):
                pass
            with VectorIndex.load(directory, TestEmbeddings()) as index:
                hits = index.search("attention", k=1, mode="dense")

        self.assertEqual(hits[0]["chunk"]["chunk_id"], "chunk-a")
        self.assertAlmostEqual(hits[0]["dense"], 1.0, places=5)

    def test_hybrid_search_excludes_references_by_default(self):
        chunks = [
            make_chunk("chunk-text", "attention mechanism"),
            make_chunk("chunk-reference", "attention mechanism", "reference"),
        ]
        with tempfile.TemporaryDirectory() as directory:
            with VectorIndex.create(chunks, TestEmbeddings(), directory) as index:
                hits = index.search("attention", k=2, mode="hybrid")

        self.assertEqual(
            [hit["chunk"]["chunk_id"] for hit in hits], ["chunk-text"])

    def test_rebuilding_replaces_old_collection_records(self):
        with tempfile.TemporaryDirectory() as directory:
            with VectorIndex.create(
                [make_chunk("old", "old content")],
                TestEmbeddings(),
                directory,
            ):
                pass
            with VectorIndex.create(
                [make_chunk("new", "new content")],
                TestEmbeddings(),
                directory,
            ) as index:
                hits = index.search("new", k=5, mode="dense")

        self.assertEqual(
            [hit["chunk"]["chunk_id"] for hit in hits], ["new"])

    def test_create_rejects_duplicate_chunk_ids(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError, "Chunk IDs must be unique"):
                VectorIndex.create(
                    [
                        make_chunk("chunk-a", "first"),
                        make_chunk("chunk-a", "duplicate"),
                    ],
                    TestEmbeddings(),
                    directory,
                )


if __name__ == "__main__":
    unittest.main()
