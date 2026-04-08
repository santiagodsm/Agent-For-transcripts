from __future__ import annotations

from collections import defaultdict

from TranscriptAgent.schemas import RawTranscript, TopicSegment


def segment_transcript(transcript: RawTranscript) -> list[TopicSegment]:
    buckets: dict[str, list[tuple[int, str, str | None]]] = defaultdict(list)

    for i, turn in enumerate(transcript.turns):
        topic = _classify_topic(turn.text)
        buckets[topic].append((i, turn.text, turn.speaker))

    segments: list[TopicSegment] = []
    for idx, (topic, rows) in enumerate(buckets.items(), start=1):
        start_turn, end_turn = rows[0][0], rows[-1][0]
        speakers = sorted({s for _, _, s in rows if s})
        texts = [t for _, t, _ in rows]
        full_text = "\n".join(texts)
        summary = " ".join(texts[:2])[:300]
        segments.append(
            TopicSegment(
                segment_id=f"seg-{idx}",
                title=topic,
                summary=summary,
                start_turn=start_turn,
                end_turn=end_turn,
                speakers=speakers,
                full_text=full_text,
                meeting_date=transcript.meeting_date,
            )
        )
    return segments


def _classify_topic(text: str) -> str:
    l = text.lower()
    if any(k in l for k in ["decision", "decide", "agreed", "confirm"]):
        return "Decisions and Confirmations"
    if any(k in l for k in ["governance", "mdm", "dictionary", "catalog"]):
        return "Data Governance"
    if any(k in l for k in ["agent", "orchestrator", "langgraph", "rag"]):
        return "Agent Architecture"
    if any(k in l for k in ["action", "owner", "due", "next step"]):
        return "Actions and Next Steps"
    return "General Discussion"
