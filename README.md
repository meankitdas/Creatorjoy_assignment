# 🎬 Dual-Video RAG Chatbot

Compare **two social-media videos** (YouTube + Instagram Reels) with a
streaming, citation-grounded RAG assistant. Paste two URLs → the app pulls
transcripts + metadata, computes engagement, embeds transcripts into a vector
DB, and lets a creator chat with a LangGraph agent that **streams answers,
cites the exact (video, chunk), and remembers the conversation**.

Everything downstream of the two input URLs is **fully dynamic** — no canned
answers, no hard-coded video facts.

---

## 1. What it does (maps 1:1 to the task)

| Requirement                                                                                       | Where it lives                                           |
| ------------------------------------------------------------------------------------------------- | -------------------------------------------------------- |
| Take two video URLs (YouTube + IG Reels)                                                          | `frontend` ingest bar → `POST /ingest`                   |
| Pull transcript + metadata (views, likes, comments, creator, followers, hashtags, date, duration) | `backend/app/ingestion.py`, `backend/app/instagram.py`   |
| Engagement rate = (likes + comments) / views × 100                                                | `ingestion.compute_engagement_rate`                      |
| Chunk + embed transcripts → vector DB, tag every chunk with `video_id` (A/B)                      | `backend/app/vectorstore.py`                             |
| RAG chat (LangGraph) for the 5 required questions                                                 | `backend/app/graph.py`                                   |
| Stream + cite sources + memory across turns                                                       | SSE in `main.py`, citations + `MemorySaver` checkpointer |
| Side-by-side video cards + chat panel                                                             | `frontend/components/VideoCard.tsx`, `ChatPanel.tsx`     |

The five sample questions all work and are wired as one-click chips in the UI:

1. Why did Video A get more engagement than Video B?
2. What's the engagement rate of each?
3. Compare the hooks in the first 5 seconds.
4. Who's the creator of Video B and what's their follower count?
5. Suggest improvements for B based on what worked in A.

---

## 2. Architecture

```
┌──────────────┐   POST /ingest    ┌────────────────────────────────────────┐
│  Next.js UI  │ ────────────────► │              FastAPI backend             │
│ (React 19)   │                   │                                          │
│              │                   │  ingestion ─┬─ yt-dlp (YT+IG metadata)   │
│  Video A/B   │ ◄──── metadata ── │             ├─ instaloader (IG + follow) │
│  cards       │                   │             ├─ youtube-transcript-api    │
│              │                   │             └─ faster-whisper (local STT) │
│  Chat panel  │   POST /chat      │                                          │
│  (SSE stream)│ ◄═══ tokens ═════ │  vectorstore ─ embeddings → Qdrant       │
│              │ ◄═══ citations ══ │     (Azure OpenAI emb. or local BGE)     │
│              │                   │                                          │
└──────────────┘                   │  graph (LangGraph) ─ retrieve → generate │
                                    │     ├─ MemorySaver (per-thread memory)   │
                                    │     └─ LLM: Azure OpenAI (gpt-4o-mini)   │
                                    │              / OpenAI / Claude / Gemini  │
                                    │              / Ollama  (pluggable)       │
                                    └────────────────────────────────────────┘
```

**Request flow**

1. `/ingest` resolves platform, pulls metadata for both videos **concurrently**,
   computes engagement, extracts transcripts, chunks + embeds them, and upserts
   into Qdrant tagged with `session_id` + `video_id` + `chunk_index`.
2. `/chat` runs a LangGraph state machine: `retrieve` (vector search over this
   session's chunks + a factual metadata block) → `generate` (LLM streams
   tokens). Tokens are pushed to the browser over SSE; citations follow.
3. Memory is kept per `thread_id` by LangGraph's checkpointer, so follow-ups
   ("improve B based on that") keep full context.

---

## 3. Tech stack & why

| Layer         | Choice                                                                                             | Why this one                                                                                                                  |
| ------------- | -------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------- |
| Frontend      | **Next.js 16 / React 19**                                                                          | Required option; fast, SSE-friendly via fetch streams.                                                                        |
| Backend       | **FastAPI**                                                                                        | Native async + SSE; cleanest Python/LangChain fit.                                                                            |
| Orchestration | **LangGraph**                                                                                      | Explicit retrieve→generate graph, built-in checkpointer for real cross-turn memory, first-class token streaming.              |
| Embeddings    | **FastEmbed BGE-small (local)** default; OpenAI optional                                           | BGE-small-en-v1.5 is a top small retriever; running it locally makes indexing **~$0** — decisive at 1000 creators/day.        |
| Vector DB     | **Qdrant**                                                                                         | Same client for local-persistent (dev) and a managed cluster (prod); fast HNSW; payload filtering on `session_id`/`video_id`. |
| LLM           | **Pluggable**: Ollama (default, local/free), OpenAI, Anthropic, Gemini                             | Demo runs key-free on Ollama; flip one env var for `gpt-4o-mini` quality.                                                     |
| Transcript    | **youtube-transcript-api** (YT captions) + **yt-dlp/instaloader + faster-whisper** (IG / fallback) | Captions are instant + free; Whisper local covers everything else at $0.                                                      |

---

## 4. Run it

### Prerequisites

- Python 3.13, Node 20+, `ffmpeg` (for Whisper), and either Ollama **or** an LLM API key.

### One command

```bash
./run.sh
```

Then open **http://localhost:3000**.

### Manual

```bash
# Backend
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
# (default .env uses local Ollama + local embeddings; no keys needed)
.venv/bin/uvicorn app.main:app --port 8000

# Frontend (new terminal)
cd frontend
npm install && npm run dev
```

### Switching to hosted (highest quality)

Edit `backend/.env`:

```env
LLM_PROVIDER=openai
LLM_MODEL=gpt-4o-mini
OPENAI_API_KEY=sk-...
# optional: hosted embeddings
EMBEDDING_PROVIDER=openai
```

### Instagram authentication (required by IG, not by us)

Instagram blocks anonymous scraping. Provide **one** of these in `backend/.env`
so `instaloader`/`yt-dlp` can authenticate:

```env
YTDLP_COOKIES_FROM_BROWSER=chrome
# or
INSTAGRAM_USERNAME=...
INSTAGRAM_PASSWORD=...
# or a saved instaloader session:
INSTAGRAM_SESSION_FILE=/abs/path/to/session
```

YouTube needs no auth. The pipeline degrades gracefully: if a transcript can't
be extracted (e.g. a music-only reel), metadata + engagement still work and the
chat simply has no transcript chunks for that video.

---

## 5. Cost & scalability at 1000 creators/day — the reasoning

**Assumptions per creator session:** 2 videos, ~3–5 min each, ~750 words of
transcript each (~1,000 tokens), one comparison conversation of ~6 turns. So
per session ≈ **2k tokens to embed**, and chat ≈ **~12k input + ~3k output
tokens** (retrieved chunks + metadata + history across turns).

At **1000 creators/day** = ~30k sessions/month.

### 5.1 The dominant cost is **transcription**, not the LLM

Short-form RAG is cheap on tokens. The expensive part is turning audio into
text. This is where the architecture is opinionated:

| Transcription strategy          | Unit cost        | 30k sessions/mo (60k videos) | Notes                                        |
| ------------------------------- | ---------------- | ---------------------------- | -------------------------------------------- |
| YouTube captions API            | **$0**           | $0                           | Use whenever captions exist (most YT).       |
| **faster-whisper, self-hosted** | ~$0 marginal     | **~$0** (amortized GPU/CPU)  | Default. Batched on a worker pool.           |
| AssemblyAI / hosted STT         | ~$0.12–0.40 / hr | **$1.2k–$8k/mo**             | Convenient but the single biggest line item. |

➡️ **Decision:** captions-first, then **local Whisper**. This removes the
largest variable cost entirely. A handful of CPU/GPU workers clears 60k short
videos/month comfortably, and `base`/`distil` Whisper is plenty for retrieval.

### 5.2 Embeddings: local BGE ≈ $0 vs hosted

- **FastEmbed BGE-small (default):** runs on the same box, **$0 marginal**.
- **OpenAI `text-embedding-3-small`:** ~$0.02 / 1M tokens → 30k sessions ×
  ~2k tokens = **~$1.2/month**. Negligible either way, but local keeps data
  in-house and removes a network hop. BGE-small (MTEB-competitive) gives
  retrieval quality on par with hosted small models for this task.

### 5.3 LLM: the real quality/cost lever

Using current rates ([OpenAI pricing](https://openai.com/api/pricing/)):

| Model                          | Input /1M | Output /1M | Est. cost @ 30k sessions/mo\* | Quality                                   |
| ------------------------------ | --------- | ---------- | ----------------------------- | ----------------------------------------- |
| **Ollama llama3.2:3b (local)** | $0        | $0         | **$0**                        | Good for demos / cost-floor               |
| **gpt-4o-mini**                | $0.15     | $0.60      | **~$108/mo**                  | **Best $/quality — recommended for prod** |
| gpt-4o / large models          | $2.50     | $10        | ~$1,800/mo                    | Overkill for short-video comparison       |
| Claude 3.5 Sonnet              | $3.00     | $15        | ~$2,400/mo                    | Highest reasoning, highest cost           |

\* ~12k in + 3k out tokens/session × 30k sessions.

➡️ **Decision:** `gpt-4o-mini` is the sweet spot in production — ~**$108/month
of LLM spend** for 1000 creators/day, with strong synthesis quality. The
demo defaults to **local Ollama ($0)** so it runs with zero keys, and you flip
one env var to go hosted.

### 5.4 Total cost-at-scale (recommended prod config)

captions/local-Whisper + local-BGE + `gpt-4o-mini` ≈
**~$110–150/month all-in** for 1000 creators/day (LLM dominates; STT + embeds
near-zero because they're self-hosted), plus a small Qdrant + worker footprint.
The same workload on hosted STT + a large LLM would be **$4k–10k/month** — this
design is **~30–50× cheaper at equal-or-better retrieval quality.**

### 5.5 Why this is the highest-quality / lowest-cost approach

- **Push the variable cost to $0** where quality is "good enough" (STT,
  embeddings) and **spend only on the LLM**, where quality is actually visible
  to the creator.
- **Captions-first** avoids re-transcribing content that's already text.
- **Local Whisper + local BGE** mean per-session marginal cost is essentially
  just the `gpt-4o-mini` tokens — linear, predictable, and tiny.
- **Pluggable everything**: if a cheaper/better model ships tomorrow, it's a
  one-line env change, no rewrite.

### 5.6 Honest "better alternatives" (as asked)

- **Quality ceiling:** if a customer needs the absolute best synthesis, route
  _only the final answer_ turn to a frontier model while keeping retrieval +
  routine turns on `gpt-4o-mini`. Quality where it's seen, cost where it isn't.
- **Throughput ceiling:** swap self-hosted Whisper for **AssemblyAI** only if
  you can't operate GPU workers — you trade ~$1–8k/month for zero ops.
- **Embedding quality:** BGE-**large** or `text-embedding-3-large` lifts recall
  on longer corpora; unnecessary for ~1k-token short-video transcripts.

---

## 6. Scaling the system (beyond cost)

This repo runs single-process for the demo. The production path is deliberate
and small:

- **Stateless API + workers:** move ingestion (yt-dlp + Whisper) onto a queue
  (e.g. Celery/RQ + Redis). Ingestion is the slow, bursty part; the API stays
  snappy. Workers scale horizontally and batch Whisper.
- **Qdrant cluster:** flip `QDRANT_URL` to a managed/clustered Qdrant. Code is
  unchanged — payload indexes on `session_id`/`video_id` already defined.
- **Session/memory store:** the in-memory `session_store` + `MemorySaver`
  become **Redis** (metadata) and a **Postgres/Redis LangGraph checkpointer**
  (durable conversation memory) — drop-in swaps.
- **Caching:** transcripts + embeddings are content-addressable by video id;
  cache them so a re-used video never re-transcribes (big win as creators
  compare overlapping videos).
- **Backpressure & rate limits:** per-platform polite rate limiting on yt-dlp /
  instaloader; queue depth caps; retries with jitter (already using `tenacity`).

---

## 7. Tests

```bash
cd backend
.venv/bin/python tests/smoke_test.py          # offline: math, chunking, embeddings, Qdrant round-trip
.venv/bin/python tests/e2e_test.py <session>  # live: multi-turn chat + memory + citations
```

## 8. Project layout

```
assignment/
├── run.sh                      # launches Ollama + backend + frontend
├── backend/
│   ├── app/
│   │   ├── config.py           # env-driven settings (provider-agnostic)
│   │   ├── models.py           # pydantic schemas
│   │   ├── ingestion.py        # platform detect, metadata, transcript pipeline
│   │   ├── instagram.py        # instaloader path (followers, caption, media URL)
│   │   ├── embeddings.py       # FastEmbed (local) / OpenAI
│   │   ├── vectorstore.py      # Qdrant: chunk + embed + tagged upsert + search
│   │   ├── llm.py              # OpenAI/Anthropic/Gemini/Ollama factory
│   │   ├── session_store.py    # per-session video metadata
│   │   ├── graph.py            # LangGraph: retrieve → generate, memory
│   │   └── main.py             # FastAPI: /ingest, /chat (SSE), /session
│   ├── requirements.txt
│   └── .env(.example)
└── frontend/
    ├── app/ (page, layout, globals.css)
    ├── components/ (VideoCard, ChatPanel)
    └── lib/api.ts              # ingest + SSE streaming client
```
