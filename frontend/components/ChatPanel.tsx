"use client";

import { useEffect, useRef, useState } from "react";
import { Citation, streamChat } from "@/lib/api";

interface ChatMessage {
  role: "user" | "assistant";
  content: string;
  citations?: Citation[];
  streaming?: boolean;
}

const SUGGESTED = [
  "What's the engagement rate of each?",
  "Why did Video A get more engagement than Video B?",
  "Compare the hooks in the first 5 seconds.",
  "Who's the creator of Video B and what's their follower count?",
  "Suggest improvements for B based on what worked in A.",
];

export default function ChatPanel({ sessionId }: { sessionId: string | null }) {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const scrollRef = useRef<HTMLDivElement>(null);
  const threadId = useRef<string>("t-" + Math.random().toString(36).slice(2));

  useEffect(() => {
    scrollRef.current?.scrollTo({
      top: scrollRef.current.scrollHeight,
      behavior: "smooth",
    });
  }, [messages]);

  // Reset conversation when a new session (new pair of videos) is ingested.
  useEffect(() => {
    setMessages([]);
    setError(null);
    threadId.current = "t-" + Math.random().toString(36).slice(2);
  }, [sessionId]);

  async function send(text: string) {
    if (!sessionId || !text.trim() || busy) return;
    setError(null);
    setBusy(true);
    setInput("");

    setMessages((m) => [
      ...m,
      { role: "user", content: text },
      { role: "assistant", content: "", streaming: true },
    ]);

    await streamChat(
      { sessionId, message: text, threadId: threadId.current },
      {
        onToken: (t) => {
          setMessages((m) => {
            const copy = [...m];
            const last = copy[copy.length - 1];
            if (last && last.role === "assistant") last.content += t;
            return copy;
          });
        },
        onCitations: (c) => {
          setMessages((m) => {
            const copy = [...m];
            const last = copy[copy.length - 1];
            if (last && last.role === "assistant") last.citations = c;
            return copy;
          });
        },
        onDone: () => {
          setMessages((m) => {
            const copy = [...m];
            const last = copy[copy.length - 1];
            if (last && last.role === "assistant") last.streaming = false;
            return copy;
          });
          setBusy(false);
        },
        onError: (msg) => {
          setError(msg);
          setMessages((m) => {
            const copy = [...m];
            const last = copy[copy.length - 1];
            if (last && last.role === "assistant" && !last.content) {
              copy.pop();
            } else if (last && last.role === "assistant") {
              last.streaming = false;
            }
            return copy;
          });
          setBusy(false);
        },
      },
    );
  }

  return (
    <div className="card chat-card">
      <div className="chat-header">
        <h2>💬 Chat</h2>
        <span className="sub" style={{ color: "var(--muted)", fontSize: 11 }}>
          {sessionId ? "memory: on" : "ingest videos to begin"}
        </span>
      </div>

      {error && <div className="error-banner">{error}</div>}

      <div className="messages" ref={scrollRef}>
        {messages.length === 0 && (
          <div className="placeholder">
            {sessionId
              ? "Ask anything about the two videos. Responses stream live and cite the exact video + transcript chunk."
              : "Paste a YouTube and an Instagram Reel URL above, then click Analyze."}
          </div>
        )}

        {messages.map((m, i) => (
          <div key={i} className={`msg ${m.role}`}>
            <span className={m.streaming && !m.content ? "blink" : ""}>
              {m.content}
            </span>
            {m.streaming && m.content && <span className="blink" aria-hidden />}
            {m.citations && m.citations.length > 0 && (
              <div className="citations">
                <div style={{ fontSize: 10, color: "var(--muted)" }}>
                  SOURCES
                </div>
                {m.citations.map((c, j) => (
                  <div className="citation" key={j}>
                    <span className={`cid ${c.video_id}`}>
                      Video {c.video_id} · chunk {c.chunk_index}
                    </span>
                    <span>
                      ({c.platform}
                      {c.creator ? `, ${c.creator}` : ""} · score{" "}
                      {c.score.toFixed(3)}) {c.snippet}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>
        ))}
      </div>

      {sessionId && messages.length === 0 && (
        <div className="suggested">
          {SUGGESTED.map((s) => (
            <span className="chip" key={s} onClick={() => send(s)}>
              {s}
            </span>
          ))}
        </div>
      )}

      <div className="composer">
        <input
          value={input}
          disabled={!sessionId || busy}
          placeholder={sessionId ? "Ask about Video A vs B…" : "Ingest first"}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") send(input);
          }}
        />
        <button
          className="btn"
          disabled={!sessionId || busy || !input.trim()}
          onClick={() => send(input)}
        >
          {busy ? <span className="spinner" /> : null}
          Send
        </button>
      </div>
    </div>
  );
}
