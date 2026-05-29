"""Dynamic ingestion: resolve platform, pull metadata + transcript.

Strategy (all live, nothing hard-coded):
  * Detect platform from URL.
  * Use yt-dlp to extract rich metadata for BOTH YouTube & Instagram
    (views, likes, comments, uploader, follower count, hashtags, date,
    duration, thumbnail). yt-dlp exposes a uniform info dict across sites.
  * Transcript:
      - YouTube: youtube-transcript-api (free, instant captions).
      - Fallback / Instagram: download audio via yt-dlp, transcribe with
        faster-whisper locally (free). If audio can't be fetched, fall back
        to the caption/description text so the pipeline never hard-fails.
"""

from __future__ import annotations

import os
import re
import tempfile
from typing import Any, Optional

import yt_dlp

from .config import get_settings
from .models import VideoMetadata

YOUTUBE_RE = re.compile(r"(youtube\.com|youtu\.be)", re.I)
INSTAGRAM_RE = re.compile(r"instagram\.com", re.I)
HASHTAG_RE = re.compile(r"#(\w+)")


def detect_platform(url: str) -> str:
    if YOUTUBE_RE.search(url):
        return "youtube"
    if INSTAGRAM_RE.search(url):
        return "instagram"
    return "unknown"


def _auth_opts() -> dict[str, Any]:
    """Inject cookie-based auth for sites (Instagram) that require login."""
    s = get_settings()
    opts: dict[str, Any] = {}
    if s.ytdlp_cookies_file:
        opts["cookiefile"] = s.ytdlp_cookies_file
    if s.ytdlp_cookies_from_browser:
        # yt-dlp expects a tuple: (browser, profile, keyring, container)
        opts["cookiesfrombrowser"] = (s.ytdlp_cookies_from_browser,)
    return opts


def _safe_int(value: Any) -> Optional[int]:
    try:
        if value is None:
            return None
        return int(value)
    except (TypeError, ValueError):
        return None


def _extract_hashtags(*texts: Optional[str]) -> list[str]:
    found: list[str] = []
    for t in texts:
        if not t:
            continue
        for tag in HASHTAG_RE.findall(t):
            if tag.lower() not in (x.lower() for x in found):
                found.append(tag)
    return found


def _ydl_info(url: str) -> dict[str, Any]:
    """Pull the yt-dlp info dict without downloading media."""
    opts = {
        "quiet": True,
        "no_warnings": True,
        "skip_download": True,
        "noplaylist": True,
        # Pull comment count cheaply; don't fetch every comment body.
        "getcomments": False,
        **_auth_opts(),
    }
    with yt_dlp.YoutubeDL(opts) as ydl:
        return ydl.extract_info(url, download=False)


def _follower_count(info: dict[str, Any]) -> Optional[int]:
    """yt-dlp exposes channel/uploader subscriber counts on several keys."""
    for key in (
        "channel_follower_count",
        "uploader_subscriber_count",
        "subscriber_count",
        "follower_count",
    ):
        val = _safe_int(info.get(key))
        if val is not None:
            return val
    return None


def fetch_metadata(url: str, slot_id: str) -> tuple[VideoMetadata, dict[str, Any]]:
    platform = detect_platform(url)
    meta = VideoMetadata(video_id=slot_id, platform=platform, source_url=url)
    info: dict[str, Any] = {}

    try:
        if platform == "instagram":
            # Prefer instaloader for Instagram (gives follower_count reliably).
            from .instagram import fetch_instagram

            info = fetch_instagram(url) or {}
            if not info:
                # Fall back to yt-dlp (works when cookies are configured).
                info = _ydl_info(url)
        else:
            info = _ydl_info(url)
    except Exception as exc:  # noqa: BLE001 - surface as a soft note, never crash
        meta.notes.append(f"metadata fetch failed: {exc}")
        return meta, info

    if not info:
        meta.notes.append(
            "metadata unavailable (Instagram likely requires login; set "
            "INSTAGRAM_* or YTDLP_COOKIES_* env vars)"
        )
        return meta, info

    meta.native_id = info.get("id")
    meta.title = info.get("title") or info.get("fulltitle")
    meta.creator = info.get("uploader") or info.get("channel") or info.get("creator")
    meta.creator_url = info.get("uploader_url") or info.get("channel_url")
    meta.follower_count = _follower_count(info)

    meta.views = _safe_int(info.get("view_count"))
    meta.likes = _safe_int(info.get("like_count"))
    meta.comments = _safe_int(info.get("comment_count"))

    meta.upload_date = info.get("upload_date") or info.get("timestamp")
    meta.duration_seconds = (
        float(info["duration"]) if info.get("duration") is not None else None
    )
    meta.thumbnail = info.get("thumbnail")
    meta.hashtags = _extract_hashtags(
        info.get("description"),
        info.get("title"),
        " ".join(info.get("tags") or []),
    )

    meta.engagement_rate = compute_engagement_rate(
        meta.likes, meta.comments, meta.views
    )
    return meta, info


def compute_engagement_rate(
    likes: Optional[int], comments: Optional[int], views: Optional[int]
) -> Optional[float]:
    """(likes + comments) / views * 100. Returns None if data is missing."""
    if not views:  # None or zero -> undefined
        return None
    likes = likes or 0
    comments = comments or 0
    return round((likes + comments) / views * 100, 4)


# --------------------------------------------------------------------------
# Transcript extraction
# --------------------------------------------------------------------------
def _youtube_captions(native_id: str) -> Optional[str]:
    """Fetch YouTube captions. Supports youtube-transcript-api >=1.0 (.fetch)
    and falls back to the legacy <1.0 classmethod API."""
    try:
        from youtube_transcript_api import YouTubeTranscriptApi

        try:
            # 1.x instance API
            fetched = YouTubeTranscriptApi().fetch(native_id)
            parts = [s.text for s in fetched if getattr(s, "text", "").strip()]
            return " ".join(parts) if parts else None
        except AttributeError:
            # legacy 0.x classmethod API
            segments = YouTubeTranscriptApi.get_transcript(native_id)
            return " ".join(s["text"] for s in segments if s.get("text"))
    except Exception:
        return None


def _transcribe_audio_file(audio_path: str) -> Optional[str]:
    """Transcribe a local audio/video file with faster-whisper."""
    settings = get_settings()
    try:
        from faster_whisper import WhisperModel

        model = WhisperModel(
            settings.whisper_model, compute_type=settings.whisper_compute_type
        )
        segments, _ = model.transcribe(audio_path, beam_size=1)
        return " ".join(seg.text.strip() for seg in segments).strip() or None
    except Exception:
        return None


def _whisper_transcribe(url: str) -> Optional[str]:
    """Download audio with yt-dlp and transcribe locally via faster-whisper."""
    tmpdir = tempfile.mkdtemp(prefix="ingest_")
    out_tmpl = os.path.join(tmpdir, "audio.%(ext)s")
    opts = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "format": "bestaudio/best",
        "outtmpl": out_tmpl,
        "postprocessors": [{"key": "FFmpegExtractAudio", "preferredcodec": "mp3"}],
        **_auth_opts(),
    }
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            ydl.download([url])
    except Exception:
        return None

    audio_path = None
    for f in os.listdir(tmpdir):
        if f.startswith("audio"):
            audio_path = os.path.join(tmpdir, f)
            break
    if not audio_path:
        return None
    return _transcribe_audio_file(audio_path)


def _whisper_from_media_url(media_url: str) -> Optional[str]:
    """Download a direct media URL (e.g. instaloader's video_url) and
    transcribe it. faster-whisper reads the audio track directly via ffmpeg."""
    import httpx

    tmpdir = tempfile.mkdtemp(prefix="ig_")
    media_path = os.path.join(tmpdir, "media.mp4")
    try:
        with httpx.stream("GET", media_url, timeout=60, follow_redirects=True) as resp:
            resp.raise_for_status()
            with open(media_path, "wb") as fh:
                for chunk in resp.iter_bytes():
                    fh.write(chunk)
    except Exception:
        return None
    if os.path.getsize(media_path) == 0:
        return None
    return _transcribe_audio_file(media_path)


def fetch_transcript(meta: VideoMetadata, info: dict[str, Any]) -> tuple[str, str]:
    """Return (transcript_text, source_label). Never raises."""
    # 1) YouTube captions (fast & free)
    if meta.platform == "youtube" and meta.native_id:
        text = _youtube_captions(meta.native_id)
        if text and len(text) > 40:
            return text, "captions"

    # 2) Instagram: transcribe the direct video URL instaloader gave us.
    ig_media = info.get("_instaloader_video_url")
    if ig_media:
        text = _whisper_from_media_url(ig_media)
        if text and len(text) > 40:
            return text, "whisper"

    # 3) Local Whisper on yt-dlp-downloaded audio (works for IG + YT)
    text = _whisper_transcribe(meta.source_url)
    if text and len(text) > 40:
        return text, "whisper"

    # 4) Last-resort: caption/description text so the RAG store is never empty
    desc = (info.get("description") or "").strip()
    if desc:
        return desc, "description"

    return "", "none"


def ingest_one(url: str, slot_id: str) -> tuple[VideoMetadata, str]:
    """Full pipeline for a single video slot."""
    meta, info = fetch_metadata(url, slot_id)
    transcript, source = fetch_transcript(meta, info)
    meta.transcript_chars = len(transcript)
    meta.transcript_available = bool(transcript)
    meta.transcript_source = source if transcript else None
    if not transcript:
        meta.notes.append("no transcript could be extracted")
    return meta, transcript
