"""End-to-end test against the running backend: ingest + multi-turn chat."""

import json
import sys
import httpx

BASE = "http://localhost:8000"


def stream_chat(session_id, message, thread_id):
    text, citations = "", []
    with httpx.stream(
        "POST",
        f"{BASE}/chat",
        json={"session_id": session_id, "message": message, "thread_id": thread_id},
        timeout=180,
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
    session_id = sys.argv[1]
    print(f"Using session {session_id}\n")

    # Turn 1
    q1 = "Who is the creator of Video B and what's their follower count?"
    a1, c1 = stream_chat(session_id, q1, "memtest")
    print(f"Q1: {q1}\nA1: {a1}\n")

    # Turn 2 (depends on memory: 'that creator' refers to Video B's creator)
    q2 = "How many more followers do they have than Video A's creator?"
    a2, c2 = stream_chat(session_id, q2, "memtest")
    print(f"Q2: {q2}\nA2: {a2}\n")

    # Turn 3: hooks comparison (transcript-grounded, should cite chunks)
    q3 = "Compare the hooks in the first 5 seconds of each video."
    a3, c3 = stream_chat(session_id, q3, "memtest")
    print(f"Q3: {q3}\nA3: {a3}")
    print("Citations:", [(c["video_id"], c["chunk_index"]) for c in c3], "\n")

    # Turn 4: improvements
    q4 = "Suggest improvements for B based on what worked in A."
    a4, c4 = stream_chat(session_id, q4, "memtest")
    print(f"Q4: {q4}\nA4: {a4}\n")

    assert (
        "20" in a2 or "16" in a2 or "million" in a2.lower()
    ), "memory turn did not reference follower numbers"
    print("E2E MULTI-TURN + MEMORY TEST PASSED")


if __name__ == "__main__":
    main()
