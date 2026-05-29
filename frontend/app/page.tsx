"use client";

import { useState } from "react";
import { ingest, IngestResponse, VideoMetadata } from "@/lib/api";
import VideoCard from "@/components/VideoCard";
import ChatPanel from "@/components/ChatPanel";

// Hard-coded INPUTS are allowed by the task. These are sensible defaults the
// user can overwrite. Everything downstream is computed dynamically.
const DEFAULT_A = "https://www.youtube.com/watch?v=dQw4w9WgXcQ";
const DEFAULT_B = "https://www.instagram.com/reel/DX4BXLuRZY0/";

export default function Home() {
  const [urlA, setUrlA] = useState(DEFAULT_A);
  const [urlB, setUrlB] = useState(DEFAULT_B);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [data, setData] = useState<IngestResponse | null>(null);

  async function analyze() {
    setError(null);
    setLoading(true);
    setData(null);
    try {
      const res = await ingest(urlA, urlB);
      setData(res);
    } catch (e: any) {
      setError(e.message || "Ingestion failed");
    } finally {
      setLoading(false);
    }
  }

  const videoA = data?.videos.find((v) => v.video_id === "A");
  const videoB = data?.videos.find((v) => v.video_id === "B");

  return (
    <div className="app">
      <div className="header">
        <div>
          <h1>🎬 Dual-Video RAG Chatbot</h1>
          <div className="sub">
            YouTube + Instagram · transcripts embedded in Qdrant · LangGraph
            streaming chat with citations & memory
          </div>
        </div>
      </div>

      <div className="ingest-bar">
        <input
          value={urlA}
          onChange={(e) => setUrlA(e.target.value)}
          placeholder="Video A URL (YouTube)"
        />
        <input
          value={urlB}
          onChange={(e) => setUrlB(e.target.value)}
          placeholder="Video B URL (Instagram Reel)"
        />
        <button className="btn" onClick={analyze} disabled={loading}>
          {loading ? <span className="spinner" /> : null}
          {loading ? "Analyzing…" : "Analyze"}
        </button>
      </div>

      {error && <div className="error-banner">{error}</div>}
      {data && (
        <div className="sub" style={{ color: "var(--muted)", fontSize: 12 }}>
          session {data.session_id.slice(0, 8)} · {data.chunks_indexed}{" "}
          transcript chunks indexed
        </div>
      )}

      <div className="main-grid">
        {videoA ? (
          <VideoCard video={videoA} />
        ) : (
          <div className="card">
            <div className="placeholder">
              Video A card
              <br />
              (YouTube)
            </div>
          </div>
        )}

        {videoB ? (
          <VideoCard video={videoB} />
        ) : (
          <div className="card">
            <div className="placeholder">
              Video B card
              <br />
              (Instagram Reel)
            </div>
          </div>
        )}

        <ChatPanel sessionId={data?.session_id || null} />
      </div>
    </div>
  );
}
