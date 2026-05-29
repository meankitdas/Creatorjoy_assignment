"""FastAPI entrypoint: /ingest and /chat (SSE streaming)."""

from __future__ import annotations

import asyncio
import json
import uuid
from concurrent.futures import ThreadPoolExecutor

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sse_starlette.sse import EventSourceResponse

from .config import get_settings
from .graph import GRAPH, _build_context
from .ingestion import ingest_one
from .models import ChatRequest, IngestRequest, IngestResponse
from .session_store import get_videos, save_session
from .vectorstore import clear_session, index_video, search

settings = get_settings()
app = FastAPI(title="Dual-Video RAG Chatbot", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",")],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_POOL = ThreadPoolExecutor(max_workers=4)


@app.get("/health")
async def health() -> dict:
    return {
        "status": "ok",
        "llm_provider": settings.llm_provider,
        "llm_model": settings.llm_model,
        "embedding_provider": settings.embedding_provider,
    }


@app.post("/ingest", response_model=IngestResponse)
async def ingest(req: IngestRequest) -> IngestResponse:
    """Pull metadata + transcripts for both videos, embed, and index."""
    session_id = uuid.uuid4().hex
    loop = asyncio.get_event_loop()

    # Run the two (blocking, network-heavy) ingestions concurrently.
    (meta_a, transcript_a), (meta_b, transcript_b) = await asyncio.gather(
        loop.run_in_executor(_POOL, ingest_one, req.video_a_url, "A"),
        loop.run_in_executor(_POOL, ingest_one, req.video_b_url, "B"),
    )

    save_session(session_id, [meta_a, meta_b])
    clear_session(session_id)  # idempotent: start clean

    total = 0
    for meta, transcript in ((meta_a, transcript_a), (meta_b, transcript_b)):
        if transcript:
            payload = {
                "platform": meta.platform,
                "creator": meta.creator,
                "title": meta.title,
            }
            total += await loop.run_in_executor(
                _POOL,
                index_video,
                session_id,
                meta.video_id,
                transcript,
                payload,
            )

    return IngestResponse(
        session_id=session_id,
        videos=[meta_a, meta_b],
        chunks_indexed=total,
    )


@app.get("/session/{session_id}")
async def get_session(session_id: str) -> dict:
    videos = get_videos(session_id)
    if not videos:
        raise HTTPException(404, "session not found")
    return {
        "session_id": session_id,
        "videos": [v.model_dump() for v in videos.values()],
    }


@app.post("/chat")
async def chat(req: ChatRequest):
    """Stream the answer token-by-token via SSE, then emit citations."""
    if not get_videos(req.session_id):
        raise HTTPException(404, "unknown session_id; ingest first")

    async def event_gen():
        # Compute citations up front from the same retrieval the graph uses.
        cites = search(req.session_id, req.message, settings.retrieval_top_k)
        config = {"configurable": {"thread_id": f"{req.session_id}:{req.thread_id}"}}
        inputs = {
            "messages": [{"role": "user", "content": req.message}],
            "session_id": req.session_id,
        }
        try:
            async for event in GRAPH.astream_events(
                inputs, config=config, version="v2"
            ):
                if event["event"] == "on_chat_model_stream":
                    chunk = event["data"]["chunk"]
                    token = getattr(chunk, "content", "")
                    if token:
                        yield {"event": "token", "data": json.dumps({"text": token})}
            # Emit structured citations after generation completes.
            citations = [
                {
                    "video_id": c["video_id"],
                    "chunk_index": c["chunk_index"],
                    "platform": c["platform"],
                    "creator": c["creator"],
                    "snippet": (
                        (c["text"][:180] + "…") if len(c["text"]) > 180 else c["text"]
                    ),
                    "score": round(c["score"], 4),
                }
                for c in cites
            ]
            yield {"event": "citations", "data": json.dumps({"citations": citations})}
            yield {"event": "done", "data": json.dumps({"ok": True})}
        except Exception as exc:  # noqa: BLE001
            yield {"event": "error", "data": json.dumps({"message": str(exc)})}

    return EventSourceResponse(event_gen())
