from __future__ import annotations

import logging
from collections import defaultdict

from TranscriptAgent.schemas import RawTranscript, TopicSegment

logger = logging.getLogger(__name__)


def segment_transcript(transcript: RawTranscript) -> list[TopicSegment]:
    try:
        return _llm_segment(transcript)
    except Exception as exc:
        logger.warning("LLM segmentation failed (%s), falling back to heuristics.", exc)
        return _heuristic_segment(transcript)


def _llm_segment(transcript: RawTranscript) -> list[TopicSegment]:
    from TranscriptAgent.config import load_settings
    from TranscriptAgent.llm.client import get_client, parse_json_response
    from TranscriptAgent.llm.prompts import build_segmentation_prompt

    settings = load_settings()
    client = get_client()
    system, user = build_segmentation_prompt(transcript)
    raw = client.complete(model=settings.model_segmentation, system=system, user=user)
    data = parse_json_response(raw)

    segments: list[TopicSegment] = []
    for idx, seg in enumerate(data, start=1):
        start = int(seg["start_turn"])
        end = int(seg["end_turn"])
        turns_in_seg = transcript.turns[start: end + 1]
        speakers = sorted({t.speaker for t in turns_in_seg if t.speaker})
        full_text = "\n".join(t.text for t in turns_in_seg)
        segments.append(
            TopicSegment(
                segment_id=f"seg-{idx}",
                title=seg["title"],
                summary=seg["summary"],
                start_turn=start,
                end_turn=end,
                speakers=speakers,
                full_text=full_text,
                meeting_date=transcript.meeting_date,
            )
        )
    return segments


def _heuristic_segment(transcript: RawTranscript) -> list[TopicSegment]:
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
