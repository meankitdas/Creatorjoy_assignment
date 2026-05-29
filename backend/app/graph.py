"""LangGraph orchestration: retrieve -> generate, with cross-turn memory.

Why LangGraph over plain LangChain chains:
  * Explicit state machine = easy to reason about and extend.
  * Built-in checkpointer (MemorySaver) gives durable per-thread memory so
    follow-up questions ("improve B based on that") keep context automatically.
  * First-class token streaming via astream_events.
"""

from __future__ import annotations

from typing import Annotated, TypedDict

from langchain_core.messages import AnyMessage, SystemMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages

from .config import get_settings
from .llm import get_chat_model
from .session_store import format_metadata_context
from .vectorstore import search

SYSTEM_PROMPT = """You are a social-media analytics assistant helping a creator \
compare two short videos, referred to as VIDEO A and VIDEO B.

You are given:
1. STRUCTURED METADATA for both videos (authoritative for numeric facts like \
views, likes, comments, engagement rate, creator, follower count, duration, \
hashtags).
2. RETRIEVED TRANSCRIPT CHUNKS, each labeled with its video and chunk index.

Rules:
- For numeric/factual questions, use the STRUCTURED METADATA verbatim. Never \
invent numbers. If a value is N/A, say it's unavailable.
- For content questions (hooks, topics, why one outperformed), ground your \
answer in the retrieved transcript chunks and the metadata.
- ALWAYS cite sources inline using the format [Video X · chunk N] right after \
any claim drawn from a transcript chunk.
- The "hook" means roughly the first spoken lines of a video (earliest chunks).
- Be concrete and concise. When suggesting improvements for B, tie each \
suggestion to something specific that worked in A.
- Maintain the thread of the conversation; "it"/"that" refer to earlier turns.
"""


class GraphState(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    session_id: str
    context_block: str  # injected retrieval + metadata for this turn


def _build_context(session_id: str, query: str) -> str:
    s = get_settings()
    metadata = format_metadata_context(session_id)
    hits = search(session_id, query, s.retrieval_top_k)
    if hits:
        chunk_lines = [
            f"[Video {h['video_id']} · chunk {h['chunk_index']}] "
            f"(relevance {h['score']:.3f}) {h['text']}"
            for h in hits
        ]
        chunks_block = "\n\n".join(chunk_lines)
    else:
        chunks_block = "No transcript chunks retrieved for this query."
    return (
        f"=== STRUCTURED METADATA ===\n{metadata}\n\n"
        f"=== RETRIEVED TRANSCRIPT CHUNKS ===\n{chunks_block}"
    )


def retrieve_node(state: GraphState) -> dict:
    last_human = ""
    for msg in reversed(state["messages"]):
        if msg.type == "human":
            last_human = msg.content
            break
    return {"context_block": _build_context(state["session_id"], last_human)}


async def generate_node(state: GraphState) -> dict:
    model = get_chat_model()
    system = SystemMessage(content=f"{SYSTEM_PROMPT}\n\n{state['context_block']}")
    # History (already includes the new human turn via the checkpointer).
    convo = [system, *state["messages"]]
    response = await model.ainvoke(convo)
    return {"messages": [response]}


def build_graph():
    workflow = StateGraph(GraphState)
    workflow.add_node("retrieve", retrieve_node)
    workflow.add_node("generate", generate_node)
    workflow.add_edge(START, "retrieve")
    workflow.add_edge("retrieve", "generate")
    workflow.add_edge("generate", END)
    return workflow.compile(checkpointer=MemorySaver())


# Single compiled graph reused across requests (memory persists per thread_id).
GRAPH = build_graph()
