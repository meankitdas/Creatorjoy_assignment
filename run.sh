#!/usr/bin/env bash
# One-shot launcher for the Dual-Video RAG Chatbot.
# Starts: Ollama (if installed) -> FastAPI backend -> Next.js frontend.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND="$ROOT/backend"
FRONTEND="$ROOT/frontend"

echo "==> Dual-Video RAG Chatbot launcher"

# 1) Ollama (local, free LLM). Skip if you configured a hosted provider.
if command -v ollama >/dev/null 2>&1; then
  if ! curl -s --max-time 2 http://localhost:11434/api/tags >/dev/null 2>&1; then
    echo "==> starting ollama serve"
    ollama serve >/tmp/ollama.log 2>&1 &
    sleep 3
  fi
  # Ensure the configured model is present.
  MODEL="$(grep -E '^LLM_MODEL=' "$BACKEND/.env" | cut -d= -f2 || echo llama3.2:3b)"
  ollama list | grep -q "${MODEL%%:*}" || ollama pull "$MODEL"
fi

# 2) Backend
echo "==> starting FastAPI backend on :8000"
(cd "$BACKEND" && .venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000) \
  >/tmp/backend.log 2>&1 &
BACKEND_PID=$!

# 3) Frontend
echo "==> starting Next.js frontend on :3000"
(cd "$FRONTEND" && npm run dev) >/tmp/frontend.log 2>&1 &
FRONTEND_PID=$!

echo ""
echo "Backend:  http://localhost:8000  (logs: /tmp/backend.log)"
echo "Frontend: http://localhost:3000  (logs: /tmp/frontend.log)"
echo "Press Ctrl-C to stop both."

trap "kill $BACKEND_PID $FRONTEND_PID 2>/dev/null || true" INT TERM
wait
