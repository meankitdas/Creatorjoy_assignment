"""Pluggable embedding backends.

Default: FastEmbed BGE-small (local, free, 384-dim). This keeps the marginal
cost of indexing at ~$0 which matters a lot at 1000 creators/day. OpenAI
embeddings are available by flipping EMBEDDING_PROVIDER=openai.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Protocol

from .config import get_settings


class Embedder(Protocol):
    dim: int

    def embed_documents(self, texts: list[str]) -> list[list[float]]: ...
    def embed_query(self, text: str) -> list[float]: ...


class FastEmbedEmbedder:
    """Local BGE-small via fastembed. No network, no cost."""

    def __init__(self, model_name: str):
        from fastembed import TextEmbedding

        self._model = TextEmbedding(model_name=model_name)
        # Probe dimensionality once.
        self.dim = len(next(iter(self._model.embed(["dimension probe"]))))

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [vec.tolist() for vec in self._model.embed(texts)]

    def embed_query(self, text: str) -> list[float]:
        return next(iter(self._model.embed([text]))).tolist()


class OpenAIEmbedder:
    """Hosted OpenAI embeddings (also works against Azure OpenAI via
    base_url). Dimensionality is probed at init so Qdrant is sized correctly
    regardless of which embedding deployment is used."""

    def __init__(self, model_name: str, api_key: str, base_url: str | None = None):
        from langchain_openai import OpenAIEmbeddings

        self._model = OpenAIEmbeddings(
            model=model_name, api_key=api_key, base_url=base_url
        )
        self.dim = len(self._model.embed_query("dimension probe"))

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._model.embed_documents(texts)

    def embed_query(self, text: str) -> list[float]:
        return self._model.embed_query(text)


@lru_cache
def get_embedder() -> Embedder:
    s = get_settings()
    if s.embedding_provider == "openai":
        if not s.openai_api_key:
            raise RuntimeError("EMBEDDING_PROVIDER=openai but OPENAI_API_KEY unset")
        return OpenAIEmbedder(
            s.openai_embedding_model, s.openai_api_key, s.openai_base_url
        )
    return FastEmbedEmbedder(s.fastembed_model)
