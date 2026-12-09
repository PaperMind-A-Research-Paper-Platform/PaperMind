import numpy as np
from langchain_core.embeddings import Embeddings

MODEL_NAME = "BAAI/bge-small-en-v1.5"
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "


class Embedder(Embeddings):
    """LangChain embedding adapter for the project's BGE model."""

    def __init__(self, model_name=MODEL_NAME):
        from sentence_transformers import SentenceTransformer
        self.model = SentenceTransformer(model_name)

    def embed_documents(self, texts):
        vectors = self.model.encode(
            texts,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return np.asarray(vectors, dtype="float32").tolist()

    def embed_query(self, query):
        # BGE models expect an instruction prefix on the query side only
        return self.embed_documents([QUERY_PREFIX + query])[0]
