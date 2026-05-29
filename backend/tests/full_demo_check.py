"""Full demo verification: ingest a YouTube + Instagram pair, then run all
five required questions through the streaming chat API. Mirrors exactly what
the frontend does. Run with the backend live on :8000."""

import json
import httpx

BASE = "http://localhost:8000"
VIDEO_A = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
VIDEO_B = "https://www.instagram.com/reel/DX4BXLuRZY0/"

QUESTIONS = [
    "What's the engagement rate of each?",
    "Why did Video A get more engagement than Video B?",
    "Compare the hooks in the first 5 seconds.",
    "Who's the creator of Video B and what's their follower count?",
    "Suggest improvements for B based on what worked in A.",
]


def stream_chat(session_id, message, thread_id="demo"):
    text, citations = "", []
    with httpx.stream(
        "POST",
        f"{BASE}/chat",
        json={"session_id": session_id, "message": message, "thread_id": thread_id},
        timeout=240,
    ) as r:
        event = None
        for line in r.iter_lines():
            if line.startswith("event:"):
                event = line[6:].strip()
            elif line.startswith("data:"):
                data = json.loads(line[5:].strip())
                if event == "token":
                    text += data["text"]
                elif event == "citations":
                    citations = data["citations"]
    return text, citations


def main():
    print("==> Ingesting (YouTube A + Instagram B)…")
    r = httpx.post(
        f"{BASE}/ingest",
        json={"video_a_url": VIDEO_A, "video_b_url": VIDEO_B},
        timeout=300,
    )
    r.raise_for_status()
    d = r.json()
    sid = d["session_id"]
    print(f"   session={sid[:8]} chunks={d['chunks_indexed']}")
    for v in d["videos"]:
        print(
            f"   Video {v['video_id']} [{v['platform']}] "
            f"creator={v['creator']} followers={v['follower_count']} "
            f"ER={v['engagement_rate']}% transcript={v['transcript_source']}"
        )

    assert len(d["videos"]) == 2
    assert any(v["platform"] == "youtube" for v in d["videos"])
    assert any(v["platform"] == "instagram" for v in d["videos"])
    for v in d["videos"]:
        assert v["engagement_rate"] is not None, f"missing ER for {v['video_id']}"
        assert v["follower_count"] is not None, f"missing followers {v['video_id']}"

    print("\n==> Running the 5 required questions (memory shared thread):\n")
    for i, q in enumerate(QUESTIONS, 1):
        ans, cites = stream_chat(sid, q)
        assert ans.strip(), f"empty answer for Q{i}"
        cite_str = ", ".join(f"{c['video_id']}#{c['chunk_index']}" for c in cites)
        print(f"Q{i}: {q}")
        print(f"A{i}: {ans.strip()[:400]}")
        print(f"    sources: [{cite_str}]\n")

    print("ALL DEMO CHECKS PASSED ✅")


if __name__ == "__main__":
    main()
