from __future__ import annotations

import logging
import re

from TranscriptAgent.schemas import ExtractionResult, Idea, TopicSegment

logger = logging.getLogger(__name__)

ENTITY_PATTERN = re.compile(r"\b([A-Z][A-Za-z0-9_-]{2,})\b")


def extract_from_segment(segment: TopicSegment) -> ExtractionResult:
    try:
        return _llm_extract(segment)
    except Exception as exc:
        logger.warning("LLM extraction failed (%s), falling back to heuristics.", exc)
        return _heuristic_extract(segment)


def _llm_extract(segment: TopicSegment) -> ExtractionResult:
    from TranscriptAgent.config import load_settings
    from TranscriptAgent.llm.client import get_client, parse_json_response
    from TranscriptAgent.llm.prompts import build_extraction_prompt

    settings = load_settings()
    client = get_client()
    system, user = build_extraction_prompt(segment)
    raw = client.complete(model=settings.model_extraction, system=system, user=user)
    data = parse_json_response(raw)

    result = ExtractionResult()

    result.entities = [str(e) for e in data.get("entities", [])]
    result.decisions = [str(d) for d in data.get("decisions", [])]
    result.questions = [str(q) for q in data.get("questions", [])]

    result.actions = [
        f"{a.get('description', '')} [owner: {a.get('owner') or 'unassigned'}]"
        for a in data.get("actions", [])
    ]

    ideas: list[Idea] = []
    for idx, item in enumerate(data.get("ideas", [])):
        ideas.append(
            Idea(
                idea_id=f"{segment.segment_id}-idea-{idx}",
                statement=item.get("statement", ""),
                speaker=item.get("speaker"),
                stance=item.get("stance", "proposed"),
                supersedes=None,
                reasoning=item.get("reasoning", ""),
                topic=segment.title,
                meeting_date=segment.meeting_date,
            )
        )
    result.ideas = ideas
    return result


def _heuristic_extract(segment: TopicSegment) -> ExtractionResult:
    lines = [l.strip() for l in segment.full_text.splitlines() if l.strip()]
    result = ExtractionResult()
    ideas: list[Idea] = []

    for idx, line in enumerate(lines):
        low = line.lower()
        result.entities.extend([e for e in ENTITY_PATTERN.findall(line) if e.lower() not in {"the", "and"}])

        if "?" in line:
            result.questions.append(line)
        if any(k in low for k in ["action", "owner", "due", "next step"]):
            result.actions.append(line)
        if any(k in low for k in ["decide", "decision", "agreed", "confirmed"]):
            result.decisions.append(line)

        if any(k in low for k in ["should", "need", "must", "recommend", "approach", "position"]):
            stance = "confirmed" if "confirm" in low else "proposed"
            if any(k in low for k in ["revised", "changed", "updated", "instead"]):
                stance = "revised"
            ideas.append(
                Idea(
                    idea_id=f"{segment.segment_id}-idea-{idx}",
                    statement=line,
                    speaker=segment.speakers[0] if segment.speakers else None,
                    stance=stance,
                    supersedes=None,
                    reasoning="Heuristic extraction from meeting statement",
                    topic=segment.title,
                    meeting_date=segment.meeting_date,
                )
            )

    result.entities = sorted(set(result.entities))
    result.ideas = ideas
    return result
