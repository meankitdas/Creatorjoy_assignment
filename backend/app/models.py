"""Pydantic schemas shared across the API."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field


class VideoMetadata(BaseModel):
    """Normalized metadata for a single video. All values are pulled live."""

    video_id: str  # internal slot id: "A" or "B"
    platform: Literal["youtube", "instagram", "unknown"]
    source_url: str
    native_id: Optional[str] = None  # platform's own id

    title: Optional[str] = None
    creator: Optional[str] = None
    creator_url: Optional[str] = None
    follower_count: Optional[int] = None

    views: Optional[int] = None
    likes: Optional[int] = None
    comments: Optional[int] = None

    upload_date: Optional[str] = None  # ISO-ish string
    duration_seconds: Optional[float] = None
    hashtags: list[str] = Field(default_factory=list)
    thumbnail: Optional[str] = None

    engagement_rate: Optional[float] = None  # (likes+comments)/views*100

    transcript_chars: int = 0
    transcript_available: bool = False
    transcript_source: Optional[str] = None  # captions | whisper | description
    notes: list[str] = Field(default_factory=list)


class IngestRequest(BaseModel):
    video_a_url: str = Field(..., description="URL for slot A (YouTube/IG)")
    video_b_url: str = Field(..., description="URL for slot B (YouTube/IG)")


class IngestResponse(BaseModel):
    session_id: str
    videos: list[VideoMetadata]
    chunks_indexed: int


class ChatRequest(BaseModel):
    session_id: str
    message: str
    thread_id: str = "default"


class SourceCitation(BaseModel):
    video_id: str
    chunk_index: int
    platform: str
    creator: Optional[str] = None
    snippet: str
    score: float
