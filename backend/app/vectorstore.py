"""Qdrant-backed vector store with per-session, per-video tagging.

Every chunk is tagged with:
  * session_id  -> isolates one creator's comparison session
  * video_id    -> "A" or "B" (required by the task)
  * chunk_index -> position within that video's transcript
so citations can point at the exact (video, chunk).
"""

from __future__ import annotations

import re
import uuid
from functools import lru_cache
from typing import Optional

from qdrant_client import QdrantClient
from qdrant_client.http import models as qm

from .config import get_settings
from .embeddings import get_embedder


@lru_cache
def get_client() -> QdrantClient:
    s = get_settings()
    if s.qdrant_url:
        return QdrantClient(url=s.qdrant_url, api_key=s.qdrant_api_key)
    return QdrantClient(path=s.qdrant_path)


def ensure_collection() -> None:
    s = get_settings()
    client = get_client()
    dim = get_embedder().dim
    existing = {c.name for c in client.get_collections().collections}
    if s.qdrant_collection not in existing:
        client.create_collection(
            collection_name=s.qdrant_collection,
            vectors_config=qm.VectorParams(size=dim, distance=qm.Distance.COSINE),
        )
        # Index payload fields we filter on for fast lookups.
        for field in ("session_id", "video_id"):
            client.create_payload_index(
                collection_name=s.qdrant_collection,
                field_name=field,
                field_schema=qm.PayloadSchemaType.KEYWORD,
            )


def chunk_text(text: str, size: int, overlap: int) -> list[str]:
    """Sentence-aware sliding window chunker (no external deps)."""
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return []
    # Split into sentences, then greedily pack into ~size windows.
    sentences = re.split(r"(?<=[.!?])\s+", text)
    chunks: list[str] = []
    current = ""
    for sent in sentences:
        if len(current) + len(sent) + 1 <= size:
            current = f"{current} {sent}".strip()
        else:
            if current:
                chunks.append(current)
            # carry overlap tail into the next chunk for context continuity
            tail = current[-overlap:] if overlap and current else ""
            current = f"{tail} {sent}".strip()
            # a single very long sentence: hard-split it
            while len(current) > size:
                chunks.append(current[:size])
                current = current[size - overlap :]
    if current:
        chunks.append(current)
    return chunks


def index_video(
    session_id: str, video_id: str, transcript: str, meta_payload: dict
) -> int:
    """Chunk + embed + upsert one video's transcript. Returns chunk count."""
    s = get_settings()
    ensure_collection()
    chunks = chunk_text(transcript, s.chunk_size, s.chunk_overlap)
    if not chunks:
        return 0

    vectors = get_embedder().embed_documents(chunks)
    points = []
    for idx, (chunk, vec) in enumerate(zip(chunks, vectors)):
        points.append(
            qm.PointStruct(
                id=str(uuid.uuid4()),
                vector=vec,
                payload={
                    "session_id": session_id,
                    "video_id": video_id,
                    "chunk_index": idx,
                    "text": chunk,
                    **meta_payload,
                },
            )
        )
    get_client().upsert(collection_name=s.qdrant_collection, points=points)
    return len(chunks)


def clear_session(session_id: str) -> None:
    s = get_settings()
    ensure_collection()
    get_client().delete(
        collection_name=s.qdrant_collection,
        points_selector=qm.FilterSelector(
            filter=qm.Filter(
                must=[
                    qm.FieldCondition(
                        key="session_id", match=qm.MatchValue(value=session_id)
                    )
                ]
            )
        ),
    )


def search(
    session_id: str, query: str, top_k: int, video_id: Optional[str] = None
) -> list[dict]:
    s = get_settings()
    ensure_collection()
    qvec = get_embedder().embed_query(query)
    must = [qm.FieldCondition(key="session_id", match=qm.MatchValue(value=session_id))]
    if video_id:
        must.append(
            qm.FieldCondition(key="video_id", match=qm.MatchValue(value=video_id))
        )
    hits = get_client().search(
        collection_name=s.qdrant_collection,
        query_vector=qvec,
        query_filter=qm.Filter(must=must),
        limit=top_k,
        with_payload=True,
    )
    results = []
    for h in hits:
        p = h.payload or {}
        results.append(
            {
                "video_id": p.get("video_id"),
                "chunk_index": p.get("chunk_index"),
                "platform": p.get("platform"),
                "creator": p.get("creator"),
                "text": p.get("text", ""),
                "score": float(h.score),
            }
        )
    return results
