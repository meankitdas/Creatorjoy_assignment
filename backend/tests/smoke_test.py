"""Offline smoke test for the local RAG pieces (no API keys needed).

Uses an isolated temp Qdrant path so it never collides with a running
backend (Qdrant local mode locks its storage directory to one process).
"""

import os
import sys
import tempfile

# Make the backend package importable regardless of the cwd.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Isolate Qdrant storage BEFORE importing app modules (settings are cached).
os.environ["QDRANT_PATH"] = tempfile.mkdtemp(prefix="qdrant_smoke_")

from app.config import get_settings
from app.embeddings import get_embedder
from app.vectorstore import chunk_text, index_video, search, clear_session
from app.ingestion import compute_engagement_rate, detect_platform

# 1) engagement rate math
assert compute_engagement_rate(100, 50, 1000) == 15.0
assert compute_engagement_rate(0, 0, 0) is None
assert compute_engagement_rate(None, None, 500) == 0.0
print("engagement rate math OK")

# 2) platform detection
assert detect_platform("https://youtu.be/abc") == "youtube"
assert detect_platform("https://www.instagram.com/reel/xyz/") == "instagram"
print("platform detection OK")

# 3) chunker
text = ("This is the opening hook. " * 60).strip()
chunks = chunk_text(text, 200, 40)
assert len(chunks) > 1, chunks
print(f"chunker OK -> {len(chunks)} chunks")

# 4) embedder
emb = get_embedder()
v = emb.embed_query("hello world")
assert len(v) == emb.dim
print(f"embedder OK -> dim={emb.dim}")

# 5) index + search round-trip
sid = "smoke-session"
clear_session(sid)
n_a = index_video(
    sid,
    "A",
    "The first five seconds open with a bold question to hook viewers about money.",
    {"platform": "youtube", "creator": "Alice", "title": "A"},
)
n_b = index_video(
    sid,
    "B",
    "This video starts slowly with a long intro about the weather and gardening.",
    {"platform": "instagram", "creator": "Bob", "title": "B"},
)
print(f"indexed A={n_a} B={n_b} chunks")

hits = search(sid, "what is the hook about money", top_k=3)
assert hits, "no hits returned"
assert any(h["video_id"] == "A" for h in hits)
top = hits[0]
print(
    f"search OK -> top hit Video {top['video_id']} chunk {top['chunk_index']} score={top['score']:.3f}"
)
clear_session(sid)
print("\nALL OFFLINE SMOKE TESTS PASSED")
