"""In-memory session registry holding structured video metadata.

Keeps the two videos' metadata so the agent can answer *structured* questions
(engagement rate, creator, follower count) deterministically, while transcript
questions go through RAG. For a single-process demo this is in-memory; at
scale swap this dict for Redis (noted in the README).
"""

from __future__ import annotations

from threading import Lock
from typing import Optional

from .models import VideoMetadata

_LOCK = Lock()
_SESSIONS: dict[str, dict[str, VideoMetadata]] = {}


def save_session(session_id: str, videos: list[VideoMetadata]) -> None:
    with _LOCK:
        _SESSIONS[session_id] = {v.video_id: v for v in videos}


def get_videos(session_id: str) -> Optional[dict[str, VideoMetadata]]:
    with _LOCK:
        return _SESSIONS.get(session_id)


def format_metadata_context(session_id: str) -> str:
    """Compact, factual metadata block injected into the system prompt."""
    videos = get_videos(session_id)
    if not videos:
        return "No video metadata available."
    lines: list[str] = []
    for vid in sorted(videos):
        m = videos[vid]
        er = f"{m.engagement_rate}%" if m.engagement_rate is not None else "N/A"
        dur = f"{m.duration_seconds:.0f}s" if m.duration_seconds is not None else "N/A"
        tags = ", ".join(f"#{t}" for t in m.hashtags[:10]) or "none"
        lines.append(
            f"VIDEO {vid} [{m.platform}] \"{m.title or 'Untitled'}\"\n"
            f"  creator: {m.creator or 'N/A'} "
            f"(followers: {m.follower_count if m.follower_count is not None else 'N/A'})\n"
            f"  views: {m.views if m.views is not None else 'N/A'}, "
            f"likes: {m.likes if m.likes is not None else 'N/A'}, "
            f"comments: {m.comments if m.comments is not None else 'N/A'}\n"
            f"  engagement_rate (likes+comments)/views*100: {er}\n"
            f"  duration: {dur}, upload_date: {m.upload_date or 'N/A'}\n"
            f"  hashtags: {tags}\n"
            f"  transcript: {'yes' if m.transcript_available else 'no'} "
            f"(source: {m.transcript_source or 'none'})"
        )
    return "\n\n".join(lines)
