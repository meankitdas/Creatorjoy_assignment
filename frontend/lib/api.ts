// Backend API client. Base URL is configurable via env for deployment.
export const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE || "http://localhost:8000";

export interface VideoMetadata {
  video_id: string;
  platform: string;
  source_url: string;
  native_id?: string | null;
  title?: string | null;
  creator?: string | null;
  creator_url?: string | null;
  follower_count?: number | null;
  views?: number | null;
  likes?: number | null;
  comments?: number | null;
  upload_date?: string | null;
  duration_seconds?: number | null;
  hashtags: string[];
  thumbnail?: string | null;
  engagement_rate?: number | null;
  transcript_chars: number;
  transcript_available: boolean;
  transcript_source?: string | null;
  notes: string[];
}

export interface IngestResponse {
  session_id: string;
  videos: VideoMetadata[];
  chunks_indexed: number;
}

export interface Citation {
  video_id: string;
  chunk_index: number;
  platform: string;
  creator?: string | null;
  snippet: string;
  score: number;
}

export async function ingest(
  videoAUrl: string,
  videoBUrl: string,
): Promise<IngestResponse> {
  const res = await fetch(`${API_BASE}/ingest`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ video_a_url: videoAUrl, video_b_url: videoBUrl }),
  });
  if (!res.ok) {
    const detail = await res.text();
    throw new Error(`Ingest failed (${res.status}): ${detail}`);
  }
  return res.json();
}

// Streaming chat via SSE-over-fetch. Calls callbacks as tokens arrive.
export async function streamChat(
  params: {
    sessionId: string;
    message: string;
    threadId: string;
  },
  handlers: {
    onToken: (text: string) => void;
    onCitations: (citations: Citation[]) => void;
    onDone: () => void;
    onError: (msg: string) => void;
  },
): Promise<void> {
  const res = await fetch(`${API_BASE}/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      session_id: params.sessionId,
      message: params.message,
      thread_id: params.threadId,
    }),
  });

  if (!res.ok || !res.body) {
    handlers.onError(`Chat request failed (${res.status})`);
    return;
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  // Parse the SSE stream: events are separated by blank lines, with
  // "event:" and "data:" lines.
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    const frames = buffer.split("\n\n");
    buffer = frames.pop() || "";

    for (const frame of frames) {
      let eventType = "message";
      let data = "";
      for (const line of frame.split("\n")) {
        if (line.startsWith("event:")) eventType = line.slice(6).trim();
        else if (line.startsWith("data:")) data += line.slice(5).trim();
      }
      if (!data) continue;
      try {
        const parsed = JSON.parse(data);
        if (eventType === "token") handlers.onToken(parsed.text);
        else if (eventType === "citations")
          handlers.onCitations(parsed.citations);
        else if (eventType === "done") handlers.onDone();
        else if (eventType === "error") handlers.onError(parsed.message);
      } catch {
        // ignore malformed frame
      }
    }
  }
  handlers.onDone();
}
