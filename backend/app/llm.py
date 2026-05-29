"""Provider-agnostic chat model factory.

Swap LLM_PROVIDER among openai / anthropic / google / ollama with no code
changes. All returned models support streaming via LangChain's .astream().
"""

from __future__ import annotations

from functools import lru_cache

from .config import get_settings


@lru_cache
def get_chat_model():
    s = get_settings()
    if s.llm_provider == "openai":
        from langchain_openai import ChatOpenAI

        # base_url override enables Azure OpenAI's v1-compatible endpoint.
        return ChatOpenAI(
            model=s.llm_model,
            temperature=s.llm_temperature,
            api_key=s.openai_api_key,
            base_url=s.openai_base_url,
            streaming=True,
        )
    if s.llm_provider == "anthropic":
        from langchain_anthropic import ChatAnthropic

        return ChatAnthropic(
            model=s.llm_model,
            temperature=s.llm_temperature,
            api_key=s.anthropic_api_key,
            streaming=True,
        )
    if s.llm_provider == "google":
        from langchain_google_genai import ChatGoogleGenerativeAI

        return ChatGoogleGenerativeAI(
            model=s.llm_model,
            temperature=s.llm_temperature,
            google_api_key=s.google_api_key,
        )
    if s.llm_provider == "ollama":
        from langchain_ollama import ChatOllama

        return ChatOllama(
            model=s.llm_model, temperature=s.llm_temperature, base_url=s.ollama_base_url
        )
    raise RuntimeError(f"Unknown LLM_PROVIDER: {s.llm_provider}")
