"""Central configuration.

Everything here is driven by environment variables so the app is fully
dynamic and provider-agnostic. Nothing about a specific video, creator, or
answer is ever hard-coded — only *inputs* (the two URLs) come from the user.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    # ---- LLM provider selection -------------------------------------------
    # Pick the provider that matches the API key you have. Default to OpenAI's
    # gpt-4o-mini: the best cost/quality ratio for RAG synthesis at scale.
    # NOTE: "openai" also covers Azure OpenAI's v1-compatible endpoint — just
    # set OPENAI_BASE_URL to the Azure resource's /openai/v1 URL and use the
    # deployment name as LLM_MODEL.
    llm_provider: Literal["openai", "anthropic", "google", "ollama"] = "openai"
    llm_model: str = "gpt-4o-mini"
    llm_temperature: float = 0.2

    openai_api_key: str | None = None
    # Base URL override for OpenAI-compatible endpoints (e.g. Azure OpenAI
    # ".../openai/v1"). Leave unset for api.openai.com.
    openai_base_url: str | None = None
    anthropic_api_key: str | None = None
    google_api_key: str | None = None
    ollama_base_url: str = "http://localhost:11434"

    # ---- Embeddings -------------------------------------------------------
    # "fastembed" => local BGE-small (free, no network). "openai" => hosted
    # (also works against Azure OpenAI via OPENAI_BASE_URL).
    embedding_provider: Literal["fastembed", "openai"] = "fastembed"
    fastembed_model: str = "BAAI/bge-small-en-v1.5"  # 384-dim, fast, strong
    openai_embedding_model: str = "text-embedding-3-small"

    # ---- Vector DB (Qdrant) ----------------------------------------------
    # Local persistent path by default; set QDRANT_URL to point at a cluster
    # in production without changing any code.
    qdrant_url: str | None = None
    qdrant_api_key: str | None = None
    qdrant_path: str = "./.qdrant_data"
    qdrant_collection: str = "video_chunks"

    # ---- Chunking ---------------------------------------------------------
    chunk_size: int = 800  # characters
    chunk_overlap: int = 120
    retrieval_top_k: int = 6

    # ---- Transcription fallback ------------------------------------------
    whisper_model: str = "base"  # base = good speed/quality on CPU
    whisper_compute_type: str = "int8"

    # ---- Instagram / yt-dlp authentication -------------------------------
    # Instagram blocks unauthenticated metadata access. Provide ONE of:
    #   * YTDLP_COOKIES_FILE: path to a Netscape-format cookies.txt
    #   * YTDLP_COOKIES_FROM_BROWSER: e.g. "chrome", "safari", "firefox"
    # so yt-dlp can authenticate. Leave unset for YouTube-only runs.
    ytdlp_cookies_file: str | None = None
    ytdlp_cookies_from_browser: str | None = None

    # Optional Instagram login for the instaloader fallback. If set, we log in
    # once and reuse the session. IG_SESSION_FILE caches the session on disk.
    instagram_username: str | None = None
    instagram_password: str | None = None
    instagram_session_file: str | None = None

    # ---- Server -----------------------------------------------------------
    cors_origins: str = "*"


@lru_cache
def get_settings() -> Settings:
    return Settings()
