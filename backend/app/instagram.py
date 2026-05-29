"""Instagram-specific metadata via instaloader.

Instagram blocks anonymous scraping (HTTP 403). instaloader supports an
authenticated session which makes public Reel metadata reliably available,
including the owner's follower_count (which requires a profile lookup).

Auth resolution order (all optional, env-driven):
  1. Cached session file (INSTAGRAM_SESSION_FILE) for a username.
  2. Username + password login (INSTAGRAM_USERNAME / INSTAGRAM_PASSWORD).
  3. Anonymous (works only for some posts; will 403 on most).
"""

from __future__ import annotations

import re
from typing import Any, Optional

from .config import get_settings

SHORTCODE_RE = re.compile(r"instagram\.com/(?:reel|p|tv)/([^/?#&]+)", re.I)


def extract_shortcode(url: str) -> Optional[str]:
    m = SHORTCODE_RE.search(url)
    return m.group(1) if m else None


def _build_loader():
    import instaloader

    s = get_settings()
    L = instaloader.Instaloader(
        quiet=True,
        download_pictures=False,
        download_videos=False,
        download_video_thumbnails=False,
        download_comments=False,
        save_metadata=False,
    )
    user = s.instagram_username
    if user:
        try:
            if s.instagram_session_file:
                L.load_session_from_file(user, s.instagram_session_file)
            elif s.instagram_password:
                L.login(user, s.instagram_password)
        except Exception:
            # Fall back to anonymous; caller handles failure gracefully.
            pass
    return L


def fetch_instagram(url: str) -> Optional[dict[str, Any]]:
    """Return a yt-dlp-style info dict, or None if it can't be fetched."""
    shortcode = extract_shortcode(url)
    if not shortcode:
        return None
    try:
        import instaloader

        L = _build_loader()
        post = instaloader.Post.from_shortcode(L.context, shortcode)

        follower_count = None
        try:
            profile = post.owner_profile
            follower_count = profile.followers
        except Exception:
            follower_count = None

        caption = post.caption or ""
        hashtags = list(post.caption_hashtags) if caption else []

        return {
            "id": shortcode,
            "title": caption[:120] if caption else None,
            "description": caption,
            "uploader": post.owner_username,
            "uploader_url": f"https://www.instagram.com/{post.owner_username}/",
            "channel_follower_count": follower_count,
            "view_count": getattr(post, "video_view_count", None),
            "like_count": post.likes,
            "comment_count": post.comments,
            "duration": getattr(post, "video_duration", None),
            "upload_date": post.date_utc.strftime("%Y%m%d") if post.date_utc else None,
            "thumbnail": post.url,
            "tags": hashtags,
            "_instaloader_video_url": post.video_url if post.is_video else None,
        }
    except Exception:
        return None
